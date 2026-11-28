"""The describers of Anthropic and Google beside OpenAI's (`describe.py`): what each sends, what it takes for an answer,
and the choice of one by name. No call leaves the machine: each SDK's client is replaced by one that records."""

import asyncio
import base64
from types import SimpleNamespace

import pytest

from opendockit import AnthropicImageDescriber, GeminiImageDescriber, OpenAIImageDescriber, image_describer
from opendockit.describe import (
    DEFAULT_ANTHROPIC_MODEL,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_MODEL,
    FIGURE_PROMPT,
    PROVIDERS,
    TEXT_CHECK_PROMPT,
)
from opendockit.models import DocumentImage, ImageKind, SectionKind
from tests import builder


def _image(kind: ImageKind = ImageKind.FIGURE, tiles: tuple[bytes, ...] = ()) -> DocumentImage:
    return DocumentImage(id=1, data=builder.png_bytes(), mime_type="image/png", width=10, height=10, kind=kind,
                         section_kind=SectionKind.PAGE, section_index=1, tiles=tiles)


class _AnthropicClient:
    """Stands for `anthropic.AsyncAnthropic`: `messages.create` records its arguments and answers in turn."""

    def __init__(self, *answers, stop_reason: str = "end_turn") -> None:
        self.calls: list[dict] = []
        self._answers = list(answers)
        self._stop_reason = stop_reason
        self.messages = SimpleNamespace(create=self._create)
        self.closed = False

    async def _create(self, **arguments):
        self.calls.append(arguments)
        text = self._answers.pop(0)
        blocks = [SimpleNamespace(type="thinking", thinking="", text="what the model thought"), SimpleNamespace(type="text", text=text)]
        return SimpleNamespace(stop_reason=self._stop_reason, content=blocks)

    async def close(self) -> None:
        self.closed = True


class _GeminiClient:
    """Stands for `google.genai.Client`: `aio.models.generate_content` records its arguments and answers in turn."""

    def __init__(self, *answers) -> None:
        self.calls: list[dict] = []
        self._answers = list(answers)
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._generate), aclose=self._aclose)
        self.closed = False

    async def _generate(self, **arguments):
        self.calls.append(arguments)
        return SimpleNamespace(text=self._answers.pop(0))

    async def _aclose(self) -> None:
        self.closed = True


class TestAnthropic:
    def test_the_picture_goes_as_a_base64_block_before_the_prompt(self):
        client = _AnthropicClient("A bar chart of sales by region")
        image = _image()

        answer = asyncio.run(AnthropicImageDescriber(client).describe(image))

        assert answer == "A bar chart of sales by region"
        (call,) = client.calls
        assert call["model"] == DEFAULT_ANTHROPIC_MODEL and call["max_tokens"] >= 4096
        (message,) = call["messages"]
        picture, text = message["content"]
        assert message["role"] == "user" and text == {"type": "text", "text": FIGURE_PROMPT}
        assert picture == {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                      "data": base64.standard_b64encode(image.data).decode()}}

    def test_only_the_text_blocks_of_the_answer_are_taken(self):
        client = _AnthropicClient("Total 1,250.00")

        assert asyncio.run(AnthropicImageDescriber(client).describe(_image(ImageKind.PAGE))) == "Total 1,250.00"

    def test_a_refusal_is_a_failure_not_a_decoration(self):
        """A declined answer carries text that says so; taken for the answer it would stand in the document."""
        client = _AnthropicClient("I can't help with that.", stop_reason="refusal")

        assert asyncio.run(AnthropicImageDescriber(client).describe(_image(ImageKind.PAGE))) == ""

    def test_a_picture_called_empty_gets_the_second_look(self):
        client = _AnthropicClient("SKIP", "Invoice 4471")

        assert asyncio.run(AnthropicImageDescriber(client).describe(_image())) == "Invoice 4471"
        assert [call["messages"][0]["content"][-1]["text"] for call in client.calls] == [FIGURE_PROMPT, TEXT_CHECK_PROMPT]

    def test_a_tall_picture_goes_as_its_tiles_with_a_note(self):
        client = _AnthropicClient("text")
        tiles = (builder.png_bytes(), builder.png_bytes(), builder.png_bytes())

        asyncio.run(AnthropicImageDescriber(client, model_name="claude-haiku-5-5").describe(_image(ImageKind.PAGE, tiles)))

        content = client.calls[0]["messages"][0]["content"]
        assert client.calls[0]["model"] == "claude-haiku-5-5"
        assert [block["type"] for block in content] == ["image", "image", "image", "text"] and "3 tile(s)" in content[-1]["text"]

    def test_the_kind_of_the_picture_is_sent_as_it_is(self):
        client = _AnthropicClient("text")
        image = DocumentImage(id=1, data=b"jpeg bytes", mime_type="image/jpeg", width=10, height=10, kind=ImageKind.PAGE,
                              section_kind=SectionKind.PAGE, section_index=1)

        asyncio.run(AnthropicImageDescriber(client).describe(image))

        assert client.calls[0]["messages"][0]["content"][0]["source"]["media_type"] == "image/jpeg"

    def test_the_client_made_here_gets_the_timeout_and_the_retries_and_is_closed(self, monkeypatch):
        anthropic = pytest.importorskip("anthropic")
        made = []

        class Client:
            api_key = "a-key"

            def __init__(self, **options):
                self.options, self.closed = options, False
                made.append(self)

            async def close(self):
                self.closed = True

        monkeypatch.setattr(anthropic, "AsyncAnthropic", Client)
        describer = AnthropicImageDescriber(timeout=7.0, max_retries=4)

        async def run() -> None:
            describer.check()
            assert not made[0].closed
            await describer.aclose()

        asyncio.run(run())

        assert made[0].options == {"timeout": 7.0, "max_retries": 4} and made[0].closed

    @pytest.mark.parametrize("held", ["api_key", "auth_token", "credentials"])
    def test_any_credentials_the_client_resolved_pass_the_check(self, monkeypatch, held):
        anthropic = pytest.importorskip("anthropic")

        class Client:
            api_key = auth_token = credentials = None

            def __init__(self, **options):
                setattr(self, held, "resolved")

            async def close(self):
                pass

        monkeypatch.setattr(anthropic, "AsyncAnthropic", Client)
        describer = AnthropicImageDescriber()

        async def run() -> None:
            describer.check()
            await describer.aclose()

        asyncio.run(run())

    def test_a_client_passed_in_is_not_checked_or_closed(self):
        client = _AnthropicClient()
        describer = AnthropicImageDescriber(client)

        async def run() -> None:
            describer.check()
            await describer.aclose()

        asyncio.run(run())

        assert not client.closed

    def test_without_a_key_the_check_says_so(self, monkeypatch, tmp_path):
        pytest.importorskip("anthropic")
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE", "ANTHROPIC_CONFIG_DIR", "ANTHROPIC_FEDERATION_RULE_ID",
                     "ANTHROPIC_IDENTITY_TOKEN", "ANTHROPIC_IDENTITY_TOKEN_FILE"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("USERPROFILE", str(tmp_path))
        describer = AnthropicImageDescriber()

        async def run() -> None:
            try:
                describer.check()
            finally:
                await describer.aclose()

        with pytest.raises(RuntimeError, match="No Anthropic credentials were found"):
            asyncio.run(run())

    def test_with_a_key_a_client_is_made_for_each_event_loop_and_closed(self, monkeypatch):
        pytest.importorskip("anthropic")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key-for-a-test")
        describer = AnthropicImageDescriber(timeout=7.0, max_retries=4)
        clients = []

        async def run() -> None:
            describer.check()
            clients.append(describer._anthropic())
            assert describer._anthropic() is clients[-1]
            await describer.aclose()

        asyncio.run(run())
        asyncio.run(run())

        assert clients[0] is not clients[1] and clients[0].max_retries == 4


class TestGemini:
    def test_the_prompt_and_the_picture_go_as_parts(self):
        pytest.importorskip("google.genai")
        client = _GeminiClient("A bar chart of sales by region")
        image = _image()

        answer = asyncio.run(GeminiImageDescriber(client).describe(image))

        assert answer == "A bar chart of sales by region"
        (call,) = client.calls
        prompt, picture = call["contents"]
        assert call["model"] == DEFAULT_GEMINI_MODEL and prompt == FIGURE_PROMPT
        assert picture.inline_data.data == image.data and picture.inline_data.mime_type == "image/png"

    def test_an_answer_without_text_is_a_failure(self):
        pytest.importorskip("google.genai")
        client = _GeminiClient(None)

        assert asyncio.run(GeminiImageDescriber(client).describe(_image(ImageKind.PAGE))) == ""

    def test_a_picture_called_empty_gets_the_second_look(self):
        pytest.importorskip("google.genai")
        client = _GeminiClient("SKIP", "NONE")

        assert asyncio.run(GeminiImageDescriber(client).describe(_image())) == "SKIP"
        assert [call["contents"][0] for call in client.calls] == [FIGURE_PROMPT, TEXT_CHECK_PROMPT]

    def test_a_tall_picture_goes_as_its_tiles_with_a_note(self):
        pytest.importorskip("google.genai")
        client = _GeminiClient("text")
        tiles = (builder.png_bytes(), builder.png_bytes())

        asyncio.run(GeminiImageDescriber(client, model_name="gemini-3.8-flash").describe(_image(ImageKind.PAGE, tiles)))

        (call,) = client.calls
        assert call["model"] == "gemini-3.8-flash" and len(call["contents"]) == 3 and "2 tile(s)" in call["contents"][0]

    def test_without_a_key_the_check_raises(self, monkeypatch):
        pytest.importorskip("google.genai")
        for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_GENAI_USE_ENTERPRISE"):
            monkeypatch.delenv(name, raising=False)
        describer = GeminiImageDescriber()

        async def run() -> None:
            describer.check()

        with pytest.raises(ValueError):
            asyncio.run(run())

    def test_with_a_key_a_client_is_made_for_each_event_loop_and_closed(self, monkeypatch):
        pytest.importorskip("google.genai")
        monkeypatch.setenv("GEMINI_API_KEY", "a-key-for-a-test")
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        describer = GeminiImageDescriber(timeout=7.0)
        clients = []

        async def run() -> None:
            describer.check()
            clients.append(describer._gemini())
            assert describer._gemini() is clients[-1]
            await describer.aclose()

        asyncio.run(run())
        asyncio.run(run())

        assert clients[0] is not clients[1]

    def test_the_client_made_here_gets_the_timeout_in_milliseconds_and_the_attempts_and_is_closed(self, monkeypatch):
        genai = pytest.importorskip("google.genai")
        made = []

        class Client:
            def __init__(self, http_options):
                self.http_options, self.closed = http_options, False
                self.aio = SimpleNamespace(aclose=self._aclose)
                made.append(self)

            async def _aclose(self):
                self.closed = True

        monkeypatch.setattr(genai, "Client", Client)
        describer = GeminiImageDescriber(timeout=7.0, max_retries=4)

        async def run() -> None:
            describer.check()
            assert not made[0].closed
            await describer.aclose()

        asyncio.run(run())

        options = made[0].http_options
        assert options.timeout == 7000 and options.retry_options.attempts == 5 and made[0].closed

    def test_a_client_passed_in_is_not_closed(self):
        client = _GeminiClient()
        describer = GeminiImageDescriber(client)

        async def run() -> None:
            describer.check()
            await describer.aclose()

        asyncio.run(run())

        assert not client.closed


class TestChoosingAProvider:
    def test_each_name_gives_its_describer_with_its_default_model(self):
        assert isinstance(image_describer(), OpenAIImageDescriber)
        assert isinstance(image_describer("anthropic"), AnthropicImageDescriber)
        assert isinstance(image_describer("gemini"), GeminiImageDescriber)
        assert {name: model for name, (_, model) in PROVIDERS.items()} == {
            "openai": DEFAULT_MODEL, "anthropic": DEFAULT_ANTHROPIC_MODEL, "gemini": DEFAULT_GEMINI_MODEL}
        assert image_describer("anthropic")._model_name == DEFAULT_ANTHROPIC_MODEL
        assert image_describer("gemini", model_name="gemini-3.8-flash", timeout=5.0)._model_name == "gemini-3.8-flash"
        assert image_describer("gemini", timeout=5.0, max_retries=0)._timeout == 5.0
        assert image_describer("anthropic", max_retries=0)._max_retries == 0

    def test_another_name_is_refused_in_a_fixed_sentence(self):
        with pytest.raises(ValueError, match="The vision provider must be one of: openai, anthropic, gemini."):
            image_describer("another")

    def test_the_command_line_takes_the_provider_and_its_model(self, tmp_path, monkeypatch, capsys):
        from opendockit.cli import main

        made = []

        class Fake:
            def __init__(self, model_name):
                made.append(model_name)

            def check(self):
                pass

            async def describe(self, image):
                return "A bar chart"

            async def aclose(self):
                pass

        (tmp_path / "a.png").write_bytes(builder.png_bytes())
        monkeypatch.chdir(tmp_path)
        monkeypatch.setitem(PROVIDERS, "gemini", (Fake, "the-default-of-gemini"))
        monkeypatch.setitem(PROVIDERS, "anthropic", (Fake, "the-default-of-anthropic"))

        for arguments in (["--provider", "gemini"], ["--provider", "anthropic", "--model", "another-model"]):
            monkeypatch.setattr("sys.argv", ["opendockit", "a.png", "--describe", *arguments])
            assert main() == 0 and "A bar chart" in capsys.readouterr().out

        assert made == ["the-default-of-gemini", "another-model"]

    def test_the_command_line_refuses_a_provider_it_does_not_know(self, tmp_path, monkeypatch, capsys):
        from opendockit.cli import main

        (tmp_path / "a.png").write_bytes(builder.png_bytes())
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr("sys.argv", ["opendockit", "a.png", "--describe", "--provider", "another"])

        with pytest.raises(SystemExit):
            main()
        assert "invalid choice" in capsys.readouterr().err
