"""The metadata key of exported files.

Parquet, HDF5 and CSV exports (:meth:`srim.output.Results.to_parquet`, ``to_hdf5``, ``to_csv``)
carry a JSON metadata document under this key. The export implementation is private.
"""

from ._export import METADATA_KEY

__all__ = ["METADATA_KEY"]
