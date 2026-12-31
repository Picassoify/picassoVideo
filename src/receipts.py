"""Price one visible review image. The host owns actual token accounting."""


def review_receipt(job, file, width, height, digest, assets, unit):
    patches = ((width + 31) // 32) * ((height + 31) // 32)
    return {
        "owner": "video", "job": job, "assetIds": assets,
        "verdict": "TIMING_ONLY" if job == "proxy" else "INSPECT_CUTS",
        "next": str(file),
        "bill": {"width": width, "height": height, "tokens": (patches * 6 + 4) // 5,
                 "rule": "Picasso 32px patches x 1.2", "unit": unit, "hash": digest[:20]},
        "tokensSpent": None,
        "steal": "Check timing on the proxy." if job == "proxy" else "Compare both sides of each cut on the sheet.",
        "leave": "Reserve full frames for a cut, type beat or match edge.",
        "test": "Check the encoded master before delivery.",
    }
