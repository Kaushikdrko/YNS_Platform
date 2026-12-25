"""Regression coverage for the job importer using the public-page fetcher."""

from unittest.mock import Mock

from app.services import job_posting_import as importer



def test_import_extracts_text_through_the_shared_page_fetcher(monkeypatch):
    monkeypatch.setattr(
        importer.socket, "getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("93.184.216.34", 80))],
    )
    connect = Mock(return_value=Mock())
    monkeypatch.setattr(importer.socket, "create_connection", connect)
    redirect = Mock(status=302)
    redirect.getheader.return_value = "/careers"
    response = Mock(status=200)
    response.getheader.return_value = "text/html"
    response.read1.side_effect = [b"<h1>Acme</h1><script>hidden</script><p>Build tools</p>", b""]
    connection = Mock()
    connection.getresponse.side_effect = [redirect, response]
    monkeypatch.setattr(importer.http.client, "HTTPConnection", Mock(return_value=connection))
    generate = Mock(return_value={"company": "Acme", "job_description": "Build tools"})
    monkeypatch.setattr(importer, "call_gemini", generate)

    draft = importer.import_posting("http://example.com/job")

    assert draft.posting_url == "http://example.com/job"
    assert generate.call_args.kwargs["contents"] == "Acme\nBuild tools"
    assert [call.args[:2] for call in connection.request.call_args_list] == [
        ("GET", "/job"), ("GET", "/careers"),
    ]
    assert connect.call_count == connection.close.call_count == 2


def test_public_reader_shuts_down_the_socket_at_its_deadline(monkeypatch):
    from threading import Event

    import pytest

    stopped = Event()
    sock = Mock()
    sock.shutdown.side_effect = lambda how: stopped.set()
    monkeypatch.setattr(importer.socket, "create_connection", Mock(return_value=sock))
    monkeypatch.setattr(
        importer.socket, "getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("93.184.216.34", 80))],
    )
    connection = Mock()
    response = connection.getresponse.return_value
    response.status = 200
    response.getheader.return_value = "text/plain"

    def wait_for_shutdown(_size):
        if not stopped.wait(1):
            pytest.fail("The socket was not shut down")
        return b""

    response.read1.side_effect = wait_for_shutdown
    monkeypatch.setattr(importer.http.client, "HTTPConnection", Mock(return_value=connection))

    with pytest.raises(ValueError, match="took too long"):
        importer.fetch_public_page("http://example.com/public", timeout_seconds=0.1)

    sock.shutdown.assert_called_once_with(importer.socket.SHUT_RDWR)
    response.close.assert_called_once()
    connection.close.assert_called_once()


def test_research_reader_favors_main_content_within_text_limit(monkeypatch):
    monkeypatch.setattr(
        importer.socket, "getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("93.184.216.34", 80))],
    )
    monkeypatch.setattr(importer.socket, "create_connection", Mock(return_value=Mock()))
    connection = Mock()
    response = connection.getresponse.return_value
    response.status = 200
    response.getheader.return_value = "text/html"
    response.read1.side_effect = [b"<nav>" + b"Menu " * 100 + b"</nav><main>Our mission is writing.</main>", b""]
    monkeypatch.setattr(importer.http.client, "HTTPConnection", Mock(return_value=connection))

    url, text = importer.fetch_public_page(
        "http://example.com/about", timeout_seconds=1, max_text_chars=30, prefer_main=True,
    )
    assert url == "http://example.com/about"
    assert text == "Our mission is writing."
