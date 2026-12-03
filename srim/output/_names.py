"""The names of the result tables: one name per thing.

Each key of :meth:`srim.output.Results.to_dataframes` is also the attribute of
:class:`~srim.output.Results` that holds the table, and the name of the table in the exports,
the MCP tools and the merged results of a batched point.
"""

#: table name (a key of ``to_dataframes``) -> attribute of the results (the same name)
TABLES = {
    name: name
    for name in (
        "ioniz",
        "vacancy",
        "novac",
        "e2recoil",
        "phonon",
        "range",
        "range3d",
        "exyz",
        "backscat",
        "transmit",
        "sputter",
        "collision",
    )
}

#: deprecated attribute of :class:`~srim.output.Results` -> its table name
RENAMED_ATTRIBUTES = {"etorecoils": "e2recoil", "phonons": "phonon"}
