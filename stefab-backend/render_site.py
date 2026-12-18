"""Serve the built React site and FastAPI on the same Render origin."""
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from app.main import app as api


class Frontend(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or "." in path.split("/")[-1]:
                raise
            return await super().get_response("index.html", scope)


app = Starlette(
    lifespan=api.router.lifespan_context,
    routes=[Mount("/api", app=api), Mount("/", app=Frontend(directory="dist", html=True))],
)
