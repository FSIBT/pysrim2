# srim.mcp

The parts of the agent server that do not need the MCP SDK: the config snippets of
`pysrim2 mcp --print-config` and the activity log. The server itself
(`srim.mcp.server`) is the command's, and is not documented as an API. The tools, their
parameters and result keys are a contract: see the table in {doc}`../agents`.

## srim.mcp.connect

```{eval-rst}
.. currentmodule:: srim.mcp.connect

.. autodata:: CLIENTS
    :no-value:

.. autofunction:: snippet

.. autofunction:: pysrim2_command
```

## srim.mcp.activity

```{eval-rst}
.. currentmodule:: srim.mcp.activity

.. autoclass:: ActivityEntry
    :members: to_dict, from_dict

.. autoclass:: ActivityLog
    :members:

.. autofunction:: activity_path

.. autodata:: ANSWERS
    :no-value:
```
