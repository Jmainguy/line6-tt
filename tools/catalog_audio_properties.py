"""Decode pinned catalog model/property records, preserving unknown fields."""
import json
from pathlib import Path
import struct
from firmware_catalog_symbols import extract, IMAGE_SHA


def analyze(image):
    _, symbols = extract(image)
    base, count = struct.unpack_from("<II", image, 24)
    if base + count * 56 > len(image):
        raise ValueError("model records exceed catalog")
    models = []
    for index in range(count):
        record = struct.unpack_from("<14I", image, base + index * 56)
        name = symbols.by_id(record[2]).name
        if name not in ("ToneMatchDesktopMain", "ToneMatchGuitarFlow", "Tuner", "Bypass"):
            continue
        prop_count, prop_base = record[7], record[11]
        if prop_base + prop_count * 32 > len(image):
            raise ValueError("property records exceed catalog")
        properties = []
        for ordinal in range(prop_count):
            offset = prop_base + ordinal * 32
            words = struct.unpack_from("<8I", image, offset)
            properties.append(dict(index=ordinal, file_offset=offset,
                                   symbol_id=words[2], name=symbols.by_id(words[2]).name,
                                   raw_words=list(words)))
        outputs = []
        output_count, output_base = record[8], record[12]
        if output_base + output_count * 28 > len(image):
            raise ValueError("output records exceed catalog")
        for ordinal in range(output_count):
            offset = output_base + ordinal * 28
            words = struct.unpack_from("<7I", image, offset)
            outputs.append(dict(index=ordinal, file_offset=offset, symbol_id=words[2],
                                name=symbols.by_id(words[2]).name, raw_words=list(words)))
        models.append(dict(model_index=index, name=name, raw_words=list(record),
                           properties=properties, outputs=outputs))
    return dict(image5_sha256=IMAGE_SHA, models=models,
                scope="Catalog descriptors only; raw values are not live state or proven routing semantics.")


def scalar_read_candidates(image):
    """Catalog-to-runtime descriptor projection, NOT live policy approval.

    10087984 projects source +8/+12/+16 to runtime key/tag/wire-ID.
    Object handles and current binding lifetime are not in this catalog.
    """
    result = analyze(image)
    candidates = []
    for model in result['models']:
        for prop in model['properties']:
            words = prop['raw_words']
            tag = words[3] & 0xff
            if tag not in (1, 2, 3, 5, 7):
                continue
            candidates.append(dict(model=model['name'], name=prop['name'],
                model_index=model['model_index'], catalog_key=words[2],
                value_tag=tag, wire_property_id=words[4],
                catalog_offset=prop['file_offset'], object_handle=None,
                live_binding_verified=False, submission_authorized=False))
    return dict(image5_sha256=IMAGE_SHA, candidates=candidates,
                scope='Static scalar descriptor projection only; no approved live read entries.')


def bypass_metadata(image):
    """Exact pinned six-triple window referenced by model 66; not DSP code."""
    _, symbols = extract(image)
    base, _ = struct.unpack_from('<II', image, 24)
    model_offset = base + 66 * 56
    model = struct.unpack_from('<14I', image, model_offset)
    if model[0:4] != (6, 0x174b0, 0x60, 66):
        raise ValueError('unexpected pinned bypass model record')
    triples = []
    for index in range(6):
        offset = model[1] + index * 12
        key, tag, value = struct.unpack_from('<III', image, offset)
        triples.append(dict(file_offset=offset, raw_words=[key, tag, value],
                            key_symbol=symbols.by_id(key).name,
                            value_symbol=symbols.by_id(value).name))
    group_base, group_count = struct.unpack_from('<II', image, 32)
    memberships = []
    if group_base + group_count * 32 > len(image):
        raise ValueError('catalog group records exceed image')
    for index in range(group_count):
        offset = group_base + index * 32
        words = struct.unpack_from('<8I', image, offset)
        count, pointer = words[5:7]
        if pointer + count * 4 > len(image):
            raise ValueError('catalog membership list exceeds image')
        members = struct.unpack_from('<' + 'I' * count, image, pointer)
        for ordinal, model_id in enumerate(members):
            if model_id == 66:
                memberships.append(dict(group_index=index, group_file_offset=offset,
                    group_symbol=symbols.by_id(words[2]).name, raw_words=list(words),
                    member_file_offset=pointer + ordinal * 4, ordinal=ordinal,
                    model_index=model_id))
    return dict(image5_sha256=IMAGE_SHA, model_index=66, memberships=memberships,
                model_file_offset=model_offset, model_raw_words=list(model),
                metadata_triples=triples,
                scope='Pinned catalog metadata, not live state, DSP semantics or unity-gain proof.')


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    result = analyze((root / "evidence/derived/l6ia/image-05-decoded.bin").read_bytes())
    out = root / "evidence/derived/firmware/phase6/catalog-audio-properties.json"
    out.write_text(json.dumps(result, indent=2) + "\n")
    (out.parent / 'catalog-bypass-metadata.json').write_text(json.dumps(
        bypass_metadata((root / 'evidence/derived/l6ia/image-05-decoded.bin').read_bytes()),
        indent=2) + '\n')
    for model in result["models"]:
        print(model["model_index"], model["name"], len(model["properties"]))
