"""Service helpers.

Kept lazy to avoid importing the ML/cache stack merely by importing a
submodule such as ``app.services.data_version``.
"""

__all__ = [
    "get_cache",
    "set_cache",
    "is_redis_healthy",
    "invalidate_cache_pattern",
    "run_forecast_for_machine",
    "get_all_model_comparisons",
    "generate_production_recommendations",
    "get_components_status",
    "import_orders_data",
    "import_inventory_data",
]


def __getattr__(name):
    if name in {"get_cache", "set_cache", "is_redis_healthy", "invalidate_cache_pattern"}:
        from app.services import cache_service

        return getattr(cache_service, name)
    if name in {"run_forecast_for_machine", "get_all_model_comparisons"}:
        from app.services import forecast_service

        return getattr(forecast_service, name)
    if name in {"generate_production_recommendations", "get_components_status"}:
        from app.services import production_service

        return getattr(production_service, name)
    if name in {"import_orders_data", "import_inventory_data"}:
        from app.services import import_service

        return getattr(import_service, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
