import base64
import json
import socket
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

import httpx
import httpx2 as sdk_httpx
from PIL import Image

from app.providers import (
    GeneratedImage,
    ProviderError,
    ProviderUncertain,
    ReferenceImage,
    generate_images,
)


class OpenAIProviderTests(TestCase):
    def setUp(self):
        output = BytesIO()
        Image.new("RGB", (8, 8), "blue").save(output, format="PNG")
        self.png = output.getvalue()
        self.encoded_image = {"b64_json": base64.b64encode(self.png).decode("ascii")}
        self.calls = []

    @staticmethod
    def response(status, *, payload=None, data=None, headers=None):
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
        return httpx.Response(status, headers=headers, stream=httpx.ByteStream(data or b""))

    def use_handler(self, handler):
        def download(request):
            self.calls.append(request)
            return handler(request)

        async def sdk_request(request):
            self.calls.append(request)
            try:
                result = handler(request)
                data = await result.aread()
            except httpx.ConnectTimeout as exc:
                raise sdk_httpx.ConnectTimeout(str(exc), request=request) from None
            except httpx.ReadTimeout as exc:
                raise sdk_httpx.ReadTimeout(str(exc), request=request) from None
            return sdk_httpx.Response(result.status_code, headers=result.headers, content=data)

        for path, replacement in (
            ("app.providers.sdk._make_transport", lambda: sdk_httpx.MockTransport(sdk_request)),
            (
                "app.providers.transport._make_download_transport",
                lambda: httpx.MockTransport(download),
            ),
        ):
            client_patch = patch(path, side_effect=replacement)
            client_patch.start()
            self.addCleanup(client_patch.stop)

    def generate(self, **overrides):
        params = {
            "base_url": "https://gateway.example/compatible/v1/",
            "api_key": "test-secret",
            "model": "test-image",
            "prompt": "雪山",
            "size": "1024x1024",
            **overrides,
        }
        return generate_images("openai", **params)

    def test_text_generation_posts_json_and_returns_validated_bytes(self):
        def handler(request):
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.url.path, "/compatible/v1/images/generations")
            self.assertEqual(request.headers["authorization"], "Bearer test-secret")
            self.assertEqual(
                json.loads(request.content),
                {
                    "model": "test-image",
                    "prompt": "雪山",
                    "size": "1024x1024",
                    "output_format": "png",
                    "n": 1,
                },
            )
            return self.response(200, payload={"data": [self.encoded_image]})

        self.use_handler(handler)
        self.assertEqual(self.generate(), [GeneratedImage(self.png, "image/png", "png")])

    def test_complete_batch_uses_one_request(self):
        self.use_handler(
            lambda request: self.response(200, payload={"data": [self.encoded_image] * 2})
        )

        self.assertEqual(len(self.generate(count=2)), 2)
        self.assertEqual([json.loads(request.content)["n"] for request in self.calls], [2])

    def test_short_batch_requests_each_missing_image(self):
        self.use_handler(lambda request: self.response(200, payload={"data": [self.encoded_image]}))

        self.assertEqual(len(self.generate(count=3)), 3)
        self.assertEqual([json.loads(request.content)["n"] for request in self.calls], [3, 1, 1])

    def test_failed_follow_up_preserves_results_and_stops_remaining_requests(self):
        def handler(request):
            if json.loads(request.content)["n"] == 1:
                return self.response(502)
            return self.response(200, payload={"data": [self.encoded_image]})

        self.use_handler(handler)

        self.assertEqual(self.generate(count=3), [GeneratedImage(self.png, "image/png", "png")])
        self.assertEqual([json.loads(request.content)["n"] for request in self.calls], [3, 1])

    def test_reference_generation_automatically_selects_single_image_field(self):
        def handler(request):
            self.assertEqual(request.url.path, "/compatible/v1/images/edits")
            self.assertTrue(request.headers["content-type"].startswith("multipart/form-data;"))
            self.assertIn(b'name="image"; filename="snow.png"', request.content)
            self.assertNotIn(b'name="image[]"', request.content)
            self.assertIn(b"Content-Type: image/png", request.content)
            self.assertIn(self.png, request.content)
            self.assertIn("雪山".encode(), request.content)
            return self.response(200, payload={"data": [self.encoded_image]})

        self.use_handler(handler)
        reference = ReferenceImage(self.png, "directory/snow.png", "image/png")
        # 旧渠道保存过任一手动选项，都不能覆盖按实际图片数量选择的标准格式。
        for legacy_field in ("image", "image[]"):
            with self.subTest(legacy_field=legacy_field):
                self.assertEqual(
                    len(self.generate(reference=reference, reference_field=legacy_field)), 1
                )
        self.assertEqual(len(self.calls), 2)

    def test_explicit_drawing_options_are_sent_on_both_endpoints(self):
        def handler(request):
            if request.url.path.endswith("/generations"):
                payload = json.loads(request.content)
                self.assertEqual(payload["quality"], "low")
                self.assertEqual(payload["background"], "transparent")
                self.assertEqual(payload["output_format"], "png")
                self.assertEqual(payload["size"], "auto")
            else:
                from email import message_from_bytes, policy

                message = message_from_bytes(
                    b"Content-Type: "
                    + request.headers["content-type"].encode()
                    + b"\r\n\r\n"
                    + request.content,
                    policy=policy.default,
                )
                fields = {
                    part.get_param("name", header="content-disposition"): part.get_payload(
                        decode=True
                    )
                    for part in message.iter_parts()
                }
                self.assertEqual(fields["quality"], b"high")
                self.assertEqual(fields["background"], b"opaque")
                self.assertEqual(fields["output_format"], b"png")
            return self.response(200, payload={"data": [self.encoded_image]})

        self.use_handler(handler)
        self.assertEqual(
            len(self.generate(size="auto", quality="low", background="transparent")), 1
        )
        reference = ReferenceImage(self.png, "snow.png", "image/png")
        self.assertEqual(
            len(self.generate(reference=reference, quality="high", background="opaque")), 1
        )

    def test_url_download_is_pinned_and_does_not_forward_provider_credentials(self):
        def handler(request):
            if request.method == "POST":
                return self.response(
                    200, payload={"data": [{"url": "https://cdn.example/image?token=abc"}]}
                )
            self.assertEqual(request.url.host, "8.8.8.8")
            self.assertEqual(request.headers["host"], "cdn.example")
            self.assertEqual(request.url.query, b"token=abc")
            self.assertEqual(request.extensions["sni_hostname"], "cdn.example")
            self.assertNotIn("authorization", request.headers)
            self.assertNotIn("cookie", request.headers)
            return self.response(200, data=self.png)

        self.use_handler(handler)
        address = (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("8.8.8.8", 443))
        with patch("app.providers.transport.socket.getaddrinfo", return_value=[address]):
            self.assertEqual(self.generate(), [GeneratedImage(self.png, "image/png", "png")])
        self.assertEqual(len(self.calls), 2)

    def test_url_redirect_to_private_address_is_blocked(self):
        def handler(request):
            if request.method == "POST":
                return self.response(200, payload={"data": [{"url": "https://cdn.example/image"}]})
            return self.response(302, headers={"Location": "http://127.0.0.1/secret"})

        def resolve(host, port, **kwargs):
            ip = "8.8.8.8" if host == "cdn.example" else "127.0.0.1"
            return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, port))]

        self.use_handler(handler)
        with patch("app.providers.transport.socket.getaddrinfo", side_effect=resolve):
            with self.assertRaises(ProviderUncertain):
                self.generate()
        self.assertEqual(len(self.calls), 2)

    def test_partial_success_preserves_valid_images_and_caps_requested_count(self):
        invalid = {"b64_json": base64.b64encode(b"not an image").decode("ascii")}
        self.use_handler(
            lambda request: self.response(
                200,
                payload={
                    "data": [invalid, self.encoded_image, self.encoded_image],
                },
            )
        )
        self.assertEqual(len(self.generate(count=2)), 1)
        self.assertEqual(len(self.calls), 1)

    def test_large_response_is_rejected(self):
        self.use_handler(lambda request: self.response(200, payload={"data": [self.encoded_image]}))
        with patch("app.providers.adapters.openai.MAX_JSON_BYTES", 30):
            with self.assertRaises(ProviderUncertain):
                self.generate()

    def test_http_error_uses_public_message_without_provider_payload(self):
        self.use_handler(lambda request: self.response(401, payload={"error": "test-secret"}))
        with self.assertRaises(ProviderError) as error:
            self.generate()
        self.assertFalse(error.exception.uncertain)
        self.assertNotIn("test-secret", error.exception.message)

    def test_upstream_error_after_send_is_uncertain_and_does_not_retry(self):
        self.use_handler(lambda request: self.response(502))
        with self.assertRaises(ProviderUncertain) as error:
            self.generate()
        self.assertTrue(error.exception.uncertain)
        self.assertEqual(len(self.calls), 1)

    def test_cli_proxy_without_upstream_credentials_rejects_before_generation(self):
        self.use_handler(
            lambda request: self.response(
                503,
                headers={"Content-Type": "application/json"},
                payload={
                    "error": {
                        "message": "auth_not_found: no auth available (providers=codex, model=test-image)",
                        "type": "server_error",
                        "code": "internal_server_error",
                    },
                },
            )
        )
        with self.assertRaises(ProviderError) as error:
            self.generate()
        self.assertFalse(error.exception.uncertain)
        self.assertIn("auth_not_found", error.exception.message)
        self.assertIn("test-image", error.exception.message)
        self.assertNotIn("test-secret", error.exception.message)
        self.assertEqual(len(self.calls), 1)

    def test_unrecognized_gateway_error_is_still_uncertain(self):
        self.use_handler(
            lambda request: self.response(
                503,
                headers={"Content-Type": "application/json"},
                payload={
                    "error": {"code": "internal_server_error", "message": "Service unavailable"}
                },
            )
        )
        with self.assertRaises(ProviderUncertain):
            self.generate()
        self.assertEqual(len(self.calls), 1)

    def test_read_timeout_is_uncertain_and_does_not_retry(self):
        def handler(request):
            raise httpx.ReadTimeout("unexpected upstream stall", request=request)

        self.use_handler(handler)
        with self.assertRaises(ProviderUncertain):
            self.generate()
        self.assertEqual(len(self.calls), 1)

    def test_connect_timeout_is_a_definite_failure(self):
        def handler(request):
            raise httpx.ConnectTimeout("connection not established", request=request)

        self.use_handler(handler)
        with self.assertRaises(ProviderError) as error:
            self.generate()
        self.assertFalse(error.exception.uncertain)
        self.assertEqual(len(self.calls), 1)
