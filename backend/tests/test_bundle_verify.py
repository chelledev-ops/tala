"""The standalone bundle verifier (bundle_verify.py) accepts real bundles and catches tampering."""
import io
import json
import zipfile

import pytest

import bundle
import bundle_fixtures as fx
import bundle_verify as bv
import evidence as ev

ROOT = "tala-bundle-PKG-2026-001/"


def _commitment() -> str:
    return ev.compute_package_hash(fx.PROJECT, fx.MILESTONE, fx.DOCUMENTS)[1]


def _files(pkg=None) -> dict[str, bytes]:
    data, _ = bundle.build_bundle(pkg or fx.package(_commitment()), fx.PROJECT, fx.MILESTONE,
                                  fx.DOCUMENTS, fx.FILES, fx.USER, fx.EXPORTED_AT)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return {i.filename[len(ROOT):]: zf.read(i) for i in zf.infolist()}


def _resum(files: dict[str, bytes]) -> dict[str, bytes]:
    """Rewrite SHA256SUMS, as a tamperer who edits files and checksums together would."""
    files = dict(files)
    files.pop("SHA256SUMS")
    files["SHA256SUMS"] = bundle.checksums(files)
    return files


def _verify(files):
    report = bv.Report()
    index = bv.verify_files(files, report)
    return bv.result_of(report, index), report


def _failed(report) -> list[str]:
    return [msg for ok, msg in report.checks if not ok]


def test_intact_bundle_verifies():
    result, report = _verify(_files())
    assert result == "VERIFIED", _failed(report)
    assert any("Demo notice" in n for n in report.notes)  # digest-only document is explained


def test_unattested_bundle_passes_but_is_not_verified():
    result, report = _verify(_files(fx.package(None)))
    assert result == "NOT_ATTESTED"
    assert report.ok


def test_altered_evidence_file_is_caught_even_with_new_checksums():
    files = _files()
    files["documents/d1.pdf"] = b"%PDF-1.4\nA different ordinance\n"
    result, report = _verify(_resum(files))
    assert result == "FAILED"
    assert _failed(report) == ["Appropriation Ordinance: file matches its committed digest"]


def test_altered_file_without_new_checksums_fails_the_checksum():
    files = _files()
    files["documents/d2.png"] = b"other"
    result, report = _verify(files)
    assert result == "FAILED"
    assert "documents/d2.png matches SHA256SUMS" in _failed(report)


def test_edited_manifest_no_longer_matches_the_stellar_commitment():
    files = _files()
    manifest = json.loads(files["manifest.json"])
    manifest["project"]["name"] = "Another project"
    files["manifest.json"] = bv.canonical(manifest)
    index = json.loads(files["bundle.json"])
    index["manifest"]["sha256"] = bv.sha256(files["manifest.json"])
    files["bundle.json"] = json.dumps(index).encode()
    result, report = _verify(_resum(files))
    assert result == "FAILED"
    assert _failed(report) == ["manifest SHA-256 equals the commitment recorded on Stellar"]


def test_non_canonical_manifest_is_rejected():
    files = _files()
    files["manifest.json"] = json.dumps(json.loads(files["manifest.json"]), indent=2).encode()
    _, report = _verify(_resum(files))
    assert "manifest.json is in canonical form" in _failed(report)


def test_missing_document_file_is_reported():
    files = _files()
    del files["documents/d1.pdf"]
    result, report = _verify(files)
    assert result == "FAILED"
    assert "documents/d1.pdf is missing" in _failed(report)


def test_missing_required_file_stops_early():
    files = _files()
    del files["manifest.json"]
    result, report = _verify(files)
    assert result == "FAILED"
    assert _failed(report) == ["manifest.json is present"]


def test_extra_files_are_noted_not_failed():
    files = _files()
    files[".DS_Store"] = b"junk"
    result, report = _verify(files)
    assert result == "VERIFIED"
    assert any(".DS_Store" in n for n in report.notes)


@pytest.mark.parametrize("path", ["../x", "/etc/passwd", "a/../../b", "C:/x", "a\\b", ""])
def test_unsafe_paths(path):
    assert not bv.safe_path(path)


def test_reads_zip_and_folder(tmp_path):
    data, _ = bundle.build_bundle(fx.package(_commitment()), fx.PROJECT, fx.MILESTONE, fx.DOCUMENTS,
                                  fx.FILES, fx.USER, fx.EXPORTED_AT)
    zpath = tmp_path / "b.zip"
    zpath.write_bytes(data)
    from_zip = bv.read_bundle(zpath)
    with zipfile.ZipFile(zpath) as zf:
        zf.extractall(tmp_path / "out")
    from_dir = bv.read_bundle(tmp_path / "out" / ROOT.rstrip("/"))
    assert from_zip == from_dir == _files()


def test_zip_with_path_traversal_is_refused(tmp_path):
    zpath = tmp_path / "evil.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("../../evil.txt", b"x")
    with pytest.raises(ValueError):
        bv.read_bundle(zpath)


def test_cli_exit_codes(tmp_path, capsys):
    data, _ = bundle.build_bundle(fx.package(_commitment()), fx.PROJECT, fx.MILESTONE, fx.DOCUMENTS,
                                  fx.FILES, fx.USER, fx.EXPORTED_AT)
    zpath = tmp_path / "b.zip"
    zpath.write_bytes(data)
    assert bv.main([str(zpath)]) == 0
    assert "Result: VERIFIED" in capsys.readouterr().out
    assert bv.main([str(zpath), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["result"] == "VERIFIED"
    assert bv.main([str(tmp_path / "missing.zip")]) == 1
    assert bv.main(["--bogus"]) == 2
