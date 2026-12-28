"""Only output types that workers actually deliver are accepted.

Run from backend/:  python -m unittest discover tests
"""

import unittest

from pydantic import ValidationError

from src.public.schema.jobs import CreateJobRequest

SOURCE = {"type": "video", "uri": "https://example.com/a.mp4"}


class JobOutputsTest(unittest.TestCase):
    def test_upload_output_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            CreateJobRequest(source=SOURCE, outputs=[{"type": "upload"}])
        self.assertIn("generate_download_link", str(caught.exception))

    def test_download_link_is_accepted(self):
        job = CreateJobRequest(
            source=SOURCE, outputs=[{"type": "generate_download_link"}]
        )
        self.assertEqual(job.outputs[0].type.value, "generate_download_link")

    def test_download_link_is_the_default(self):
        job = CreateJobRequest(source=SOURCE)
        self.assertEqual(
            [o.type.value for o in job.outputs], ["generate_download_link"]
        )


if __name__ == "__main__":
    unittest.main()
