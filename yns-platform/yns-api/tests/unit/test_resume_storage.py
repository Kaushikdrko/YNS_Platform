import dataclasses

import pytest

from app.services import profile_store, resume_storage

PDF = "application/pdf"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """Local storage in a temporary folder. Supabase must not be touched."""
    root = tmp_path / "resumes"
    local = dataclasses.replace(resume_storage.settings, resume_storage_dir=str(root))
    monkeypatch.setattr(resume_storage, "settings", local)

    def no_supabase():
        raise AssertionError("Supabase was used with RESUME_STORAGE_DIR set")

    monkeypatch.setattr(resume_storage, "get_supabase_storage_client", no_supabase)
    return root


def test_a_saved_file_can_be_read_and_deleted(folder):
    resume_storage.save_resume("user/1-cv.pdf", b"first", PDF)
    assert resume_storage.read_resume("user/1-cv.pdf") == b"first"
    assert (folder / "user" / "1-cv.pdf").read_bytes() == b"first"

    resume_storage.delete_resume("user/1-cv.pdf")
    assert not (folder / "user" / "1-cv.pdf").exists()


def test_an_existing_file_is_not_overwritten(folder):
    resume_storage.save_resume("user/1-cv.pdf", b"first", PDF)
    with pytest.raises(FileExistsError):
        resume_storage.save_resume("user/1-cv.pdf", b"second", PDF)
    assert resume_storage.read_resume("user/1-cv.pdf") == b"first"


@pytest.mark.parametrize("path", ["../outside", "user/../../outside", "/etc/hosts", ".", ""])
def test_paths_that_leave_the_folder_are_refused(folder, path):
    outside = folder.parent / "outside"
    outside.write_bytes(b"keep")

    for operation in (
        lambda: resume_storage.save_resume(path, b"x", PDF),
        lambda: resume_storage.read_resume(path),
        lambda: resume_storage.delete_resume(path),
    ):
        with pytest.raises(ValueError):
            operation()
    assert outside.read_bytes() == b"keep"


def test_a_link_out_of_the_folder_is_refused(folder):
    folder.mkdir()
    (folder / "link").symlink_to(folder.parent)
    with pytest.raises(ValueError):
        resume_storage.save_resume("link/escaped", b"x", PDF)
    assert not (folder.parent / "escaped").exists()


def test_without_a_folder_supabase_is_used(monkeypatch):
    calls = []

    class Bucket:
        def upload(self, path, content, options):
            calls.append(("upload", path, content, options["upsert"]))

        def download(self, path):
            calls.append(("download", path))
            return b"remote"

        def remove(self, paths):
            calls.append(("remove", paths))

    class Client:
        class storage:
            @staticmethod
            def from_(name):
                assert name == "resumes"
                return Bucket()

    remote = dataclasses.replace(resume_storage.settings, resume_storage_dir="")
    monkeypatch.setattr(resume_storage, "settings", remote)
    monkeypatch.setattr(resume_storage, "get_supabase_storage_client", Client)

    resume_storage.save_resume("user/1-cv.pdf", b"x", PDF)
    assert resume_storage.read_resume("user/1-cv.pdf") == b"remote"
    resume_storage.delete_resume("user/1-cv.pdf")

    assert calls == [
        ("upload", "user/1-cv.pdf", b"x", "false"),
        ("download", "user/1-cv.pdf"),
        ("remove", ["user/1-cv.pdf"]),
    ]


def test_downloading_a_resume_reads_from_storage(folder, monkeypatch):
    resume_storage.save_resume("user/1-cv.pdf", b"stored", PDF)

    class Row:
        id = "resume-id"
        storage_path = "user/1-cv.pdf"
        mime_type = PDF
        file_name = "cv.pdf"
        extracted_text = None

    class Query:
        def filter(self, *_):
            return self

        order_by = filter

        def first(self):
            return Row()

    class Db:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def query(self, *_):
            return Query()

    monkeypatch.setattr(profile_store, "SessionLocal", Db)

    _, content = profile_store.download_resume_bytes("user")

    assert content == b"stored"
