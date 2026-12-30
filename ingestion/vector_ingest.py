import hashlib


def _compute_chunk_ids(plot_chunks):
    """Generate deterministic SHA-256 vector IDs for each chunk."""
    return [
        hashlib.sha256(
            f"{doc.metadata.get('row', idx)}:{idx}:{doc.page_content}".encode()
        ).hexdigest()
        for idx, doc in enumerate(plot_chunks)
    ]


def _verify_and_find_missing_vectors(pinecone_index, expected_ids, batch_size=100):
    """
    Verify exact expected vector IDs exist in Pinecone (ignores unrelated vectors).
    Returns list of missing vector IDs.
    """
    missing_ids = []
    for i in range(0, len(expected_ids), batch_size):
        batch_ids = expected_ids[i:i + batch_size]
        fetched = pinecone_index.fetch(ids=batch_ids).vectors or {}
        for vid in batch_ids:
            if vid not in fetched:
                missing_ids.append(vid)
    return missing_ids
