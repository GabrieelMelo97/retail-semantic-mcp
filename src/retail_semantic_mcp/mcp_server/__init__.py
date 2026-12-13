"""Governed MCP Server exposing the Omnichannel Retail dbt Semantic Layer."""

from retail_semantic_mcp.mcp_server.server import create_mcp_server

__all__ = ["create_mcp_server"]
