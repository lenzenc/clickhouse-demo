import numpy as np
import pyarrow as pa


def take(vocab: list[str] | pa.Array, codes: np.ndarray) -> pa.Array:
    """Build a string column from integer codes without creating Python strings per row."""
    values = vocab if isinstance(vocab, pa.Array) else pa.array(vocab, pa.string())
    return values.take(pa.array(codes, pa.int64()))


def seconds(ts: np.ndarray) -> np.ndarray:
    return ts.astype(np.uint32)
