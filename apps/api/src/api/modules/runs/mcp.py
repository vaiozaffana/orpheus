from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from uuid import UUID

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.orm import Session, sessionmaker
from starlette.types import Receive, Scope, Send

from api.modules.projects.scene import Scene
from api.modules.runs import fixture_tools as tools
from api.modules.runs.internal import InternalEndpoint, internal_scope


class FixtureTools:
    def __init__(self, factory: Callable[[], sessionmaker[Session]], secret: str) -> None:
        planning: MCPServer[None] = MCPServer("Orpheus planning tools", version="1.0.0")
        execution: MCPServer[None] = MCPServer("Orpheus scene tools", version="1.0.0")
        graph: MCPServer[None] = MCPServer("Orpheus render tools", version="1.0.0")

        @planning.tool()
        def get_plan_revision() -> dict[str, object]:
            """Return the immutable script and fixture settings approved for this run."""
            with factory().begin() as database:
                try:
                    return tools.read_plan(database, internal_scope.get())
                except tools.ToolRejected:
                    raise ToolError("Plan is unavailable for this task.") from None

        @execution.tool()
        def get_scene_spec() -> dict[str, object]:
            """Return the approved intent and scene revision for this task."""
            with factory().begin() as database:
                try:
                    return tools.read_scene(database, internal_scope.get())
                except tools.ToolRejected:
                    raise ToolError("Scene is unavailable for this task.") from None

        @execution.tool()
        def submit_scene_manifest(
            operation_key: str, revision: int, manifest: Scene
        ) -> dict[str, object]:
            """Validate and publish a native USS scene for the approved revision."""
            with factory().begin() as database:
                try:
                    return tools.submit_scene(
                        database, internal_scope.get(), operation_key, revision, manifest
                    )
                except tools.ToolRejected:
                    raise ToolError("Scene submission conflicts with its operation.") from None

        @graph.tool()
        def enqueue_render(operation_key: str) -> dict[str, object]:
            """Create or retrieve the durable render operation for validated scenes."""
            with factory().begin() as database:
                try:
                    return tools.enqueue_render(database, internal_scope.get(), operation_key)
                except tools.ToolRejected:
                    raise ToolError("Render operation is unavailable.") from None

        @graph.tool()
        def get_render_status(job_id: UUID) -> dict[str, object]:
            """Read the current status of a rendering job owned by this run."""
            with factory().begin() as database:
                try:
                    return tools.render_status(database, internal_scope.get(), job_id)
                except tools.ToolRejected:
                    raise ToolError("Render job is unavailable.") from None

        self.servers = {"planning": planning, "execution": execution, "graph": graph}
        self.apps = {
            role: server.streamable_http_app(
                stateless_http=True,
                json_response=True,
                max_request_body_size=256_000,
                transport_security=TransportSecuritySettings(
                    allowed_hosts=[
                        "127.0.0.1",
                        "127.0.0.1:*",
                        "localhost",
                        "localhost:*",
                        "[::1]",
                        "[::1]:*",
                    ],
                    allowed_origins=[],
                ),
            )
            for role, server in self.servers.items()
        }
        self.endpoint = InternalEndpoint(self.dispatch, secret, "orpheus-mcp")

    async def dispatch(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.apps[internal_scope.get().role](scope, receive, send)

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            for server in self.servers.values():
                await stack.enter_async_context(server.session_manager.run())
            yield
