"""Evidence bundle export (bundle.py): layout, digests and the Stellar reference."""
import io
import json
import zipfile

import bundle
import evidence as ev
import bundle_fixtures as fx


def _commitment() -> str:
    return ev.compute_package_hash(fx.PROJECT, fx.MILESTONE, fx.DOCUMENTS)[1]


def _build(pkg=None, files=None):
    pkg = pkg or fx.package(_commitment())
    return bundle.build_bundle(pkg, fx.PROJECT, fx.MILESTONE, fx.DOCUMENTS,
                               fx.FILES if files is None else files, fx.USER, fx.EXPORTED_AT)


def _entries(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return {i.filename: zf.read(i) for i in zf.infolist()}


def test_bundle_layout():
    data, _ = _build()
    names = sorted(_entries(data))
    root = "tala-bundle-PKG-2026-001/"
    assert all(n.startswith(root) for n in names)
    assert [n[len(root):] for n in names] == [
        "README.txt", "SHA256SUMS", "bundle.json", "documents/d1.pdf", "documents/d2.png",
        "manifest.json", "verify.py",
    ]


def test_manifest_is_the_canonical_payload_and_hashes_to_the_commitment():
    data, index = _build()
    manifest = _entries(data)["tala-bundle-PKG-2026-001/manifest.json"]
    canonical, commitment = ev.compute_package_hash(fx.PROJECT, fx.MILESTONE, fx.DOCUMENTS)
    assert manifest == canonical.encode("utf-8")
    assert ev.commitment_of(manifest) == commitment
    assert index["manifest"] == {"path": "manifest.json", "sha256": commitment, "size": len(manifest)}
    assert index["commitment"] == {"recomputed": commitment, "recorded": commitment, "matches": True}


def test_documents_carry_their_digests_and_files():
    data, index = _build()
    entries = _entries(data)
    by_id = {d["document_id"]: d for d in index["documents"]}
    assert [d["document_id"] for d in index["documents"]] == ["d1", "d2", "d3"]
    assert by_id["d1"]["file_status"] == bundle.FILE_INCLUDED
    assert by_id["d1"]["file"]["path"] == "documents/d1.pdf"
    assert by_id["d1"]["file"]["original_filename"] == "ordinance.PDF"
    assert entries["tala-bundle-PKG-2026-001/documents/d1.pdf"] == fx.FILE_A
    assert by_id["d2"]["file"]["path"] == "documents/d2.png"  # the uploaded name never becomes a path
    assert by_id["d3"]["file_status"] == bundle.FILE_NOT_STORED
    assert by_id["d3"]["file"] is None
    assert by_id["d3"]["sha256"] == "c" * 64


def test_checksums_cover_every_other_file():
    data, _ = _build()
    entries = _entries(data)
    root = "tala-bundle-PKG-2026-001/"
    lines = entries[root + "SHA256SUMS"].decode().splitlines()
    listed = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in lines}
    others = {n[len(root):] for n in entries if not n.endswith("SHA256SUMS")}
    assert set(listed) == others
    for path, digest in listed.items():
        assert ev.commitment_of(entries[root + path]) == digest


def test_soroban_reference():
    _, index = _build()
    s = index["stellar"]
    assert s["method"] == "soroban"
    assert s["network_passphrase"] == "Test SDF Network ; September 2015"
    assert s["tx_hash"] == "ab" * 32 and s["ledger"] == 123456
    assert s["contract_id"] == "C" + "A" * 55
    assert "memo_type" not in s


def test_memo_reference():
    _, index = _build(fx.package(_commitment(), method="memo"))
    assert index["stellar"]["method"] == "memo"
    assert index["stellar"]["memo_type"] == "hash"
    assert "contract_id" not in index["stellar"]


def test_two_party_reference_names_the_account_and_signers():
    _, index = _build(fx.package(_commitment(), method="two_party"))
    s = index["stellar"]
    assert s["method"] == "two_party"
    assert s["memo_type"] == "hash"
    assert s["account"] == "G" + "A" * 55
    assert s["signers"] == {"tala": "G" + "B" * 55, "reviewer": "G" + "C" * 55}
    assert "contract_id" not in s


def test_two_party_reference_carries_the_proof_for_after_a_reset():
    pkg = fx.package(_commitment(), method="two_party")
    pkg["two_party_proof"] = {"envelope_xdr": "AAAA", "signer_history": [{"type": "set_options"}],
                              "captured_at": "2026-12-18T00:00:00+00:00", "horizon": "https://horizon-testnet.stellar.org",
                              "internal": "not exported"}
    _, index = _build(pkg)
    assert index["stellar"]["proof"] == {"envelope_xdr": "AAAA", "signer_history": [{"type": "set_options"}],
                                         "captured_at": "2026-12-18T00:00:00+00:00",
                                         "horizon": "https://horizon-testnet.stellar.org"}


def test_unattested_package_has_no_stellar_reference():
    _, index = _build(fx.package(None))
    assert index["stellar"] is None
    assert index["commitment"]["recorded"] is None
    assert index["commitment"]["matches"] is None


def test_changed_records_show_as_a_mismatch():
    _, index = _build(fx.package("0" * 64))
    assert index["commitment"]["matches"] is False


def test_unreadable_and_altered_files_are_reported():
    _, index = _build(files={"d1": None, "d2": b"a different photo"})
    by_id = {d["document_id"]: d for d in index["documents"]}
    assert by_id["d1"]["file_status"] == bundle.FILE_UNAVAILABLE and by_id["d1"]["file"] is None
    assert by_id["d2"]["file_status"] == bundle.FILE_DIGEST_MISMATCH
    assert by_id["d2"]["file"]["sha256"] != by_id["d2"]["sha256"]


def test_bundles_are_reproducible():
    assert _build()[0] == _build()[0]


def test_index_records_format_spec_and_exporter():
    _, index = _build()
    assert index["format"] == "tala.evidence-bundle.v1"
    assert index["canonicalization"]["version"] == ev.CANONICALIZATION_SPEC_VERSION
    assert index["canonicalization"]["schema"] == ev.PAYLOAD_SCHEMA
    assert index["export"]["exported_by"] == fx.USER
    assert index["package"]["scope"] == "milestone"
    json.dumps(index)  # plain JSON all the way down


def test_safe_paths():
    assert bundle.safe_component("../../PKG 2026/001") == "PKG-2026-001"
    assert bundle.safe_component("...") == "package"
    assert bundle.document_path({"id": "d9", "original_filename": "x.tar.gz"}) == "documents/d9.gz"
    assert bundle.document_path({"id": "d9", "original_filename": "x.p hp"}) == "documents/d9"
    assert bundle.document_path({"id": "d9"}) == "documents/d9"


def test_bundle_ships_the_verifier_and_instructions():
    data, index = _build()
    entries = _entries(data)
    root = "tala-bundle-PKG-2026-001/"
    assert entries[root + "verify.py"] == bundle.verifier_source()
    assert b"\r\n" not in entries[root + "verify.py"]
    text = entries[root + "README.txt"].decode()
    assert index["manifest"]["sha256"] in text
    assert index["stellar"]["tx_hash"] in text
    assert "python verify.py --online" in text


def test_shipped_verifier_runs_inside_the_extracted_bundle(tmp_path):
    import subprocess
    import sys

    data, _ = _build()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        zf.extractall(tmp_path)
    folder = tmp_path / "tala-bundle-PKG-2026-001"
    run = subprocess.run([sys.executable, str(folder / "verify.py")], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "Result: VERIFIED" in run.stdout
