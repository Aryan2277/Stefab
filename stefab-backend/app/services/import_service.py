import hashlib
import io
from datetime import date
from typing import List, Optional

import pandas as pd
from loguru import logger
from sqlalchemy.orm import Session

from app.config import settings
from app.models.audit import AuditLog, DataImport
from app.models.branch import Branch
from app.models.customer_segment import CustomerSegment
from app.models.inventory import InventoryLevel, StockMovement
from app.models.machine import Machine
from app.models.order import Order
from app.models.region import Region
from app.models.user import User, UserRole
from app.schemas.upload import ImportResult
from app.services.data_version import bump_data_version, invalidate_data_cache
from app.services.forecast_service import create_forecast_run
from app.utils.branch_scope import BranchScope
from app.utils.time import business_today, utcnow


def parse_dataframe_from_file_bytes(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """Helper to parse CSV or Excel file bytes into a pandas DataFrame."""
    lower_name = filename.lower()
    if lower_name.endswith(".csv"):
        return pd.read_csv(io.BytesIO(file_bytes))
    if lower_name.endswith(".xlsx"):
        return pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl")
    raise ValueError("Unsupported file format. Please provide a .csv or .xlsx file.")


def _normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df


def _validate_row_count(df: pd.DataFrame, filename: str) -> int:
    total_rows = len(df)
    if total_rows == 0:
        raise ValueError(f"The uploaded file '{filename}' is empty.")
    if total_rows > settings.IMPORT_MAX_ROWS:
        raise ValueError(
            f"The file contains {total_rows:,} rows; the maximum allowed is "
            f"{settings.IMPORT_MAX_ROWS:,}. Split the file and import it in batches."
        )
    return total_rows


def _check_invalid_ratio(total_rows: int, rejected: int) -> None:
    ratio = rejected / total_rows if total_rows else 1.0
    if ratio > settings.IMPORT_MAX_INVALID_RATIO:
        raise ValueError(
            f"{rejected:,} of {total_rows:,} rows ({ratio:.0%}) failed validation, "
            f"which exceeds the {settings.IMPORT_MAX_INVALID_RATIO:.0%} safety threshold. "
            "The entire import was rolled back; no rows were saved."
        )


def _file_hash(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()


def _active_branch_by_code(db: Session, code: str) -> Optional[Branch]:
    return (
        db.query(Branch)
        .filter(Branch.code == code.strip().upper(), Branch.is_active == True)  # noqa: E712
        .first()
    )


def _resolve_target_branch(
    db: Session, scope: BranchScope, requested_code: Optional[str]
) -> Branch:
    """Resolve branch for import based on scope and optional branch_code."""
    user_role = (scope.user.role or "").lower()
    if user_role == UserRole.PRODUCTION_MANAGER.lower():
        if not scope.own_branch_id:
            raise ValueError("Production Manager has no assigned branch.")
        own = db.query(Branch).filter(Branch.id == scope.own_branch_id).first()
        if not own or not own.is_active:
            raise ValueError("Assigned branch is missing or inactive.")
        if requested_code:
            if requested_code.strip().upper() != own.code.upper():
                raise ValueError(
                    f"Row branch_code '{requested_code}' does not match your branch; import rejected."
                )
        return own

    # ADMIN: if branch_code provided use it; else require an explicit branch context (selected filter) when possible.
    if requested_code:
        branch = _active_branch_by_code(db, requested_code)
        if not branch:
            raise ValueError(f"Unknown or inactive branch_code '{requested_code}'.")
        return branch

    if scope.branch_id:
        branch = db.query(Branch).filter(Branch.id == scope.branch_id).first()
        if branch and branch.is_active:
            return branch

    # Fallback to user's own branch if assigned and active.
    if scope.user.branch_id:
        branch = db.query(Branch).filter(Branch.id == scope.user.branch_id).first()
        if branch and branch.is_active:
            return branch

    raise ValueError(
        "A target branch is required for this import. Provide a branch_code column or select a branch."
    )


def _check_duplicate_import(db: Session, import_type: str, file_hash: str, branch_id: int) -> None:
    marker = f"file_hash={file_hash}"
    existing = (
        db.query(DataImport)
        .filter(
            DataImport.import_type == import_type,
            DataImport.branch_id == branch_id,
            DataImport.status.in_(["success", "partial_success", "processing"]),
            DataImport.error_details.isnot(None),
            DataImport.error_details.contains(marker),
        )
        .first()
    )
    if existing:
        raise ValueError(
            "Duplicate import detected for this file and branch. This file has already been imported."
        )


def _write_failed_import(
    db: Session,
    import_type: str,
    filename: str,
    user_id: Optional[int],
    branch_id: Optional[int],
    file_hash: Optional[str],
    error: Exception,
    rejected: int,
    errors: List[str],
) -> ImportResult:
    """Record a failed attempt in its own transaction after the rollback."""
    import_id = 0
    details = str(error)
    if file_hash:
        details = f"{details}\nfile_hash={file_hash}"
    try:
        record = DataImport(
            user_id=user_id,
            branch_id=branch_id,
            import_type=import_type,
            filename=filename,
            status="failed",
            rows_imported=0,
            rows_rejected=rejected,
            error_details=details,
            imported_at=utcnow(),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        import_id = record.id
    except Exception as record_error:  # pragma: no cover - DB down
        db.rollback()
        logger.error(f"Could not persist failed import audit record: {record_error}")

    logger.error(f"{import_type} import failed for '{filename}': {error}")
    return ImportResult(
        import_id=import_id,
        filename=filename,
        import_type=import_type,
        status="failed",
        rows_imported=0,
        rows_rejected=rejected,
        errors=[str(error)] + errors[:5],
        message=f"Import failed: {error}",
    )


def import_orders_data(
    file_bytes: bytes,
    filename: str,
    scope: BranchScope,
    db: Session,
) -> ImportResult:
    """
    Validate and commit sales orders atomically with branch scoping and dedupe.
    """
    errors: List[str] = []
    total_rows = 0
    file_hash = _file_hash(file_bytes)
    target_branch_id: Optional[int] = None

    try:
        df = _normalise_columns(parse_dataframe_from_file_bytes(file_bytes, filename))

        required_cols = {
            "machine_code",
            "region_name",
            "segment_name",
            "order_date",
            "quantity",
            "unit_price",
        }
        missing_cols = required_cols - set(df.columns)
        if missing_cols:
            raise ValueError(f"Missing required columns: {', '.join(sorted(missing_cols))}")

        total_rows = _validate_row_count(df, filename)

        # Resolve branch: optional branch_code column (must be consistent) or scope default.
        requested_codes = set()
        if "branch_code" in df.columns:
            for val in df["branch_code"].dropna().tolist():
                code = str(val).strip()
                if code:
                    requested_codes.add(code.upper())
        if len(requested_codes) > 1:
            raise ValueError("All rows in a single import must target the same branch_code.")
        requested_code = next(iter(requested_codes)) if requested_codes else None
        target_branch = _resolve_target_branch(db, scope, requested_code)
        target_branch_id = target_branch.id

        _check_duplicate_import(db, "orders", file_hash, target_branch_id)

        machines = {m.model_code.upper(): m for m in db.query(Machine).all()}
        regions = {r.name.lower(): r for r in db.query(Region).all()}
        for r in list(regions.values()):
            if r.short_name:
                regions[r.short_name.lower()] = r
        segments = {s.name.lower(): s for s in db.query(CustomerSegment).all()}

        valid_orders: List[Order] = []

        for idx, row in df.iterrows():
            row_num = idx + 2  # header row offset

            if "branch_code" in df.columns and pd.notna(row.get("branch_code")):
                row_code = str(row.get("branch_code")).strip().upper()
                if row_code and row_code != target_branch.code.upper():
                    errors.append(
                        f"Row {row_num}: branch_code '{row_code}' conflicts with target branch '{target_branch.code}'."
                    )
                    continue

            m_code = str(row["machine_code"]).strip().upper()
            machine = machines.get(m_code)
            if not machine:
                errors.append(f"Row {row_num}: Machine code '{m_code}' does not exist in database.")
                continue

            r_name = str(row["region_name"]).strip().lower()
            region = regions.get(r_name)
            if not region:
                errors.append(f"Row {row_num}: Region '{row['region_name']}' is not recognized.")
                continue

            s_name = str(row["segment_name"]).strip().lower()
            segment = segments.get(s_name)
            if not segment:
                errors.append(f"Row {row_num}: Segment '{row['segment_name']}' is not recognized.")
                continue

            try:
                order_dt = pd.to_datetime(row["order_date"]).date()
            except Exception:
                errors.append(
                    f"Row {row_num}: Invalid date format in order_date "
                    f"'{row['order_date']}'. Expected YYYY-MM-DD."
                )
                continue

            try:
                qty = int(row["quantity"])
                if qty <= 0:
                    errors.append(f"Row {row_num}: Quantity must be greater than 0 (got {qty}).")
                    continue
            except Exception:
                errors.append(f"Row {row_num}: Invalid numeric quantity '{row['quantity']}'.")
                continue

            try:
                price = float(row["unit_price"])
                if price <= 0:
                    price = machine.unit_price
            except Exception:
                price = machine.unit_price

            status_val = str(row.get("status", "confirmed")).strip().lower()[:50] or "confirmed"

            valid_orders.append(
                Order(
                    machine_id=machine.id,
                    region_id=region.id,
                    segment_id=segment.id,
                    branch_id=target_branch_id,
                    order_date=order_dt,
                    quantity=qty,
                    unit_price_at_sale=price,
                    status=status_val,
                )
            )

        imported_count = len(valid_orders)
        rejected_count = len(errors)

        if imported_count == 0:
            raise ValueError(
                "No valid order rows found in the file. Errors:\n" + "\n".join(errors[:5])
            )
        _check_invalid_ratio(total_rows, rejected_count)

        # ---- single atomic transaction from here on ----
        import_record = DataImport(
            user_id=scope.user.id,
            branch_id=target_branch_id,
            import_type="orders",
            filename=filename,
            status="processing",
            rows_imported=0,
            rows_rejected=0,
            imported_at=utcnow(),
        )
        db.add(import_record)
        db.flush()

        db.bulk_save_objects(valid_orders)

        import_record.status = "success" if rejected_count == 0 else "partial_success"
        import_record.rows_imported = imported_count
        import_record.rows_rejected = rejected_count
        details = "\n".join(errors[:50]) if errors else ""
        marker = f"file_hash={file_hash}"
        import_record.error_details = (details + ("\n" if details else "") + marker) if (details or marker) else None

        db.add(
            AuditLog(
                user_id=scope.user.id,
                branch_id=target_branch_id,
                action="IMPORT_ORDERS",
                resource=f"orders ({filename})",
                details=(
                    f"Imported {imported_count} orders, rejected {rejected_count} rows "
                    f"into branch {target_branch.code}."
                ),
            )
        )

        data_version = bump_data_version(db)
        forecast_run = None
        forecast_deduplicated = False
        if settings.FORECAST_RECOMPUTE_ON_IMPORT:
            forecast_run, forecast_deduplicated = create_forecast_run(
                db, trigger_source="import", user_id=scope.user.id
            )

        db.commit()

        invalidate_data_cache()
        logger.info(
            f"Orders import '{filename}' committed {imported_count} rows at data version {data_version} "
            f"(branch {target_branch.code})."
        )

        return ImportResult(
            import_id=import_record.id,
            filename=filename,
            import_type="orders",
            status=import_record.status,
            rows_imported=imported_count,
            rows_rejected=rejected_count,
            errors=errors[:10],
            message=(
                f"Import complete: {imported_count} orders saved successfully "
                f"({rejected_count} rows skipped) for branch {target_branch.code}."
            ),
            data_version=data_version,
            forecast_run_id=forecast_run.id if forecast_run else None,
            forecast_status=forecast_run.status if forecast_run else None,
        )

    except Exception as e:
        db.rollback()
        return _write_failed_import(
            db, "orders", filename, getattr(scope.user, "id", None), target_branch_id, file_hash, e, len(errors), errors
        )


def import_inventory_data(
    file_bytes: bytes,
    filename: str,
    scope: BranchScope,
    db: Session,
) -> ImportResult:
    """
    Validate and commit inventory snapshots atomically with branch scoping and dedupe.
    """
    errors: List[str] = []
    total_rows = 0
    file_hash = _file_hash(file_bytes)
    target_branch_id: Optional[int] = None

    try:
        df = _normalise_columns(parse_dataframe_from_file_bytes(file_bytes, filename))

        required_cols = {"machine_code", "current_stock", "in_production", "safety_stock"}
        missing_cols = required_cols - set(df.columns)
        if missing_cols:
            raise ValueError(f"Missing required columns: {', '.join(sorted(missing_cols))}")

        total_rows = _validate_row_count(df, filename)

        requested_codes = set()
        if "branch_code" in df.columns:
            for val in df["branch_code"].dropna().tolist():
                code = str(val).strip()
                if code:
                    requested_codes.add(code.upper())
        if len(requested_codes) > 1:
            raise ValueError("All rows in a single import must target the same branch_code.")
        requested_code = next(iter(requested_codes)) if requested_codes else None
        target_branch = _resolve_target_branch(db, scope, requested_code)
        target_branch_id = target_branch.id

        _check_duplicate_import(db, "inventory", file_hash, target_branch_id)

        machines = {m.model_code.upper(): m for m in db.query(Machine).all()}
        default_as_of = business_today()
        valid_records: List[InventoryLevel] = []

        for idx, row in df.iterrows():
            row_num = idx + 2
            if "branch_code" in df.columns and pd.notna(row.get("branch_code")):
                row_code = str(row.get("branch_code")).strip().upper()
                if row_code and row_code != target_branch.code.upper():
                    errors.append(
                        f"Row {row_num}: branch_code '{row_code}' conflicts with target branch '{target_branch.code}'."
                    )
                    continue

            m_code = str(row["machine_code"]).strip().upper()
            machine = machines.get(m_code)
            if not machine:
                errors.append(f"Row {row_num}: Machine code '{m_code}' not found.")
                continue

            try:
                stock = max(0, int(float(row["current_stock"])))
                wip = max(0, int(float(row["in_production"])))
                safety = max(0, int(float(row["safety_stock"])))
                raw_as_of = row.get("as_of_date", default_as_of)
                as_of = (
                    default_as_of
                    if raw_as_of is None or pd.isna(raw_as_of) or str(raw_as_of).strip() == ""
                    else pd.to_datetime(raw_as_of).date()
                )
            except Exception as ex:
                errors.append(f"Row {row_num}: Invalid numeric/date values ({ex}).")
                continue

            valid_records.append(
                InventoryLevel(
                    machine_id=machine.id,
                    branch_id=target_branch_id,
                    current_stock=stock,
                    in_production=wip,
                    safety_stock=safety,
                    as_of_date=as_of,
                )
            )

        imported_count = len(valid_records)
        rejected_count = len(errors)

        if imported_count == 0:
            raise ValueError("No valid inventory rows found.")
        _check_invalid_ratio(total_rows, rejected_count)

        # ---- single atomic transaction from here on ----
        import_record = DataImport(
            user_id=scope.user.id,
            branch_id=target_branch_id,
            import_type="inventory",
            filename=filename,
            status="processing",
            rows_imported=0,
            rows_rejected=0,
            imported_at=utcnow(),
        )
        db.add(import_record)
        db.flush()

        # Ledger: capture the previous known stock for each machine before the
        # snapshots land, so every imported quantity produces a movement row.
        previous_by_machine = {}
        machine_ids = {rec.machine_id for rec in valid_records}
        if machine_ids:
            existing_rows = (
                db.query(InventoryLevel)
                .filter(
                    InventoryLevel.branch_id == target_branch_id,
                    InventoryLevel.machine_id.in_(machine_ids),
                )
                .order_by(InventoryLevel.as_of_date.desc(), InventoryLevel.id.desc())
                .all()
            )
            for existing in existing_rows:
                previous_by_machine.setdefault(existing.machine_id, existing)

        db.bulk_save_objects(valid_records)

        for record in valid_records:
            previous = previous_by_machine.get(record.machine_id)
            before = (
                previous.current_stock
                if previous is not None and previous.as_of_date <= record.as_of_date
                else 0
            )
            db.add(
                StockMovement(
                    branch_id=target_branch_id,
                    item_type="machine",
                    item_id=record.machine_id,
                    movement_type="import",
                    quantity_delta=record.current_stock - before,
                    quantity_before=before,
                    quantity_after=record.current_stock,
                    reference_type="data_import",
                    reference_id=str(import_record.id),
                    reason=f"CSV inventory import ({filename})",
                    performed_by_user_id=scope.user.id,
                    performed_by_email=scope.user.email,
                    performed_by_name=scope.user.full_name,
                    occurred_at=utcnow(),
                )
            )

        import_record.status = "success" if rejected_count == 0 else "partial_success"
        import_record.rows_imported = imported_count
        import_record.rows_rejected = rejected_count
        details = "\n".join(errors[:50]) if errors else ""
        marker = f"file_hash={file_hash}"
        import_record.error_details = (details + ("\n" if details else "") + marker) if (details or marker) else None

        db.add(
            AuditLog(
                user_id=scope.user.id,
                branch_id=target_branch_id,
                action="IMPORT_INVENTORY",
                resource=f"inventory ({filename})",
                details=f"Imported {imported_count} inventory levels for branch {target_branch.code}.",
            )
        )

        data_version = bump_data_version(db)
        db.commit()

        invalidate_data_cache()
        logger.info(
            f"Inventory import '{filename}' committed {imported_count} rows at data version {data_version} "
            f"(branch {target_branch.code})."
        )

        return ImportResult(
            import_id=import_record.id,
            filename=filename,
            import_type="inventory",
            status=import_record.status,
            rows_imported=imported_count,
            rows_rejected=rejected_count,
            errors=errors[:10],
            message=f"Inventory updated: {imported_count} records saved successfully for branch {target_branch.code}.",
            data_version=data_version,
        )

    except Exception as e:
        db.rollback()
        return _write_failed_import(
            db, "inventory", filename, getattr(scope.user, "id", None), target_branch_id, file_hash, e, len(errors), errors
        )
