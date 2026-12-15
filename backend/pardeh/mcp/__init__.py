"""Agents (MCP): a Model Context Protocol server on top of Pisheyar's application services.

Layout (see docs/mcp.md):
  registry.py      what a capability is (name, schemas, scope, side-effect class, confirmation) and the registry that holds them
  capabilities/    one module per area; each only declares capabilities that call application services (no business logic)
  security/        tokens, scopes, rate limits, confirmation, audit log, untrusted-content marking
  server.py        the one MCP server implementation (tools, resources, prompts) driven by the registry
  http.py          Streamable HTTP transport at /mcp (loopback, bearer token, Host/Origin checks)
  stdio.py         `oly-mcp`: stdio launcher that bridges to the running engine
  sampling.py      the "mcp-sampling" provider: Pisheyar's own jobs ask the connected client's model
  agent.py         the "agent" provider and the agent-driven translation / summary / glossary round trips
"""
