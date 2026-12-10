"""Estimate unchanged MSIX payload blocks; actual Store transfer is not measured."""
import sys
import zipfile
import xml.etree.ElementTree as ET

def block_map(path):
    with zipfile.ZipFile(path) as package:
        root = ET.fromstring(package.read("AppxBlockMap.xml"))
    return {f.attrib["Name"]: (int(f.attrib["Size"]), [b.attrib["Hash"] for b in f if b.tag.endswith("}Block")]) for f in root if f.tag.endswith("}File")}

def compare(old, new):
    total = reusable = 0
    for name, (size, hashes) in new.items():
        total += size
        previous = set(old.get(name, (0, []))[1])
        for i, digest in enumerate(hashes):
            if digest in previous:
                reusable += min(65536, max(0, size - i * 65536))
    return total, reusable

if __name__ == "__main__":
    total, reusable = compare(block_map(sys.argv[1]), block_map(sys.argv[2]))
    print(f"Payload bytes: {total}; reusable estimate: {reusable}; changed estimate: {total-reusable}")
    print("Uncompressed block estimate only; actual Store network transfer may differ.")
    if not total or not reusable:
        raise SystemExit("No reusable blocks identified")
