import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit as audit_mod


def make_repo(
    name="termkit",
    owner="acme",
    description="Terminal helper CLI",
    homepage_url="https://acme.dev/termkit",
    topics=None,
    license_info=None,
    visibility="PUBLIC",
    is_empty=False,
    uses_custom_og=True,
):
    return {
        "name": name,
        "owner": {"login": owner},
        "description": description,
        "homepageUrl": homepage_url,
        "repositoryTopics": (
            [{"name": "cli"}] if topics is None else [{"name": t} for t in topics]
        ),
        "licenseInfo": {"key": "mit"} if license_info is None else license_info,
        "visibility": visibility,
        "isEmpty": is_empty,
        "latestRelease": None,
        "usesCustomOpenGraphImage": uses_custom_og,
    }


def make_api_router(responses):
    def fake_api(path):
        if path in responses:
            return responses[path]
        raise AssertionError(f"Unexpected API path: {path}")

    return fake_api


class AuditHelperTests(unittest.TestCase):
    def test_api_parses_json_empty_http_and_transport_errors(self):
        with mock.patch.object(audit_mod, "gh", return_value=(0, '{"ok": true}', "")):
            self.assertEqual(audit_mod.api("repos/acme/termkit"), (200, {"ok": True}))

        with mock.patch.object(audit_mod, "gh", return_value=(0, "", "")):
            self.assertEqual(
                audit_mod.api("repos/acme/termkit/vulnerability-alerts"), (200, None)
            )

        with mock.patch.object(
            audit_mod, "gh", return_value=(1, "", "gh: Not Found (HTTP 404)")
        ):
            self.assertEqual(audit_mod.api("repos/acme/termkit/readme"), (404, None))

        with mock.patch.object(
            audit_mod, "gh", return_value=(124, "", "gh timed out after 60 s")
        ):
            self.assertEqual(audit_mod.api("repos/acme/termkit"), (0, None))


class AuditBehaviorTests(unittest.TestCase):
    def test_must_consider_and_unknown_categorization(self):
        repo = make_repo(
            description="",
            homepage_url="",
            topics=[],
            license_info={"key": "other"},
            uses_custom_og=False,
        )
        responses = {
            "repos/acme/termkit/contents": (200, [{"name": "README.md"}]),
            "repos/acme/termkit/readme": (404, None),
            "repos/acme/termkit": (
                200,
                {
                    "has_pages": True,
                    "permissions": {"admin": True},
                    "security_and_analysis": {
                        "secret_scanning": {"status": "disabled"},
                    },
                },
            ),
            "repos/acme/termkit/private-vulnerability-reporting": (500, None),
        }
        with mock.patch.object(audit_mod, "api", side_effect=make_api_router(responses)):
            row = audit_mod.audit(repo)

        self.assertEqual(
            row["must"],
            ["description", "topics", "README", "secret scanning"],
        )
        self.assertEqual(
            row["consider"],
            [
                "LICENSE not recognized by GitHub",
                "homepage (Pages site exists)",
                "social preview",
            ],
        )
        self.assertEqual(
            row["unknown"],
            ["push protection", "private vulnerability reporting"],
        )

    def test_default_vs_check_zh_readme_flag(self):
        repo = make_repo()
        base_responses = {
            "repos/acme/termkit/contents": (200, [{"name": "README.md"}]),
            "repos/acme/termkit/readme": (200, {"name": "README.md"}),
            "repos/acme/termkit": (
                200,
                {
                    "has_pages": False,
                    "permissions": {"admin": True},
                    "security_and_analysis": {
                        "secret_scanning": {"status": "enabled"},
                        "secret_scanning_push_protection": {"status": "enabled"},
                    },
                },
            ),
            "repos/acme/termkit/private-vulnerability-reporting": (
                200,
                {"enabled": True},
            ),
        }
        with mock.patch.object(
            audit_mod, "api", side_effect=make_api_router(base_responses)
        ):
            default_row = audit_mod.audit(repo)
            zh_row = audit_mod.audit(repo, check_zh_readme=True)

        self.assertEqual(default_row["consider"], [])
        self.assertEqual(zh_row["consider"], ["README.zh-CN.md"])

        with_zh_responses = dict(base_responses)
        with_zh_responses["repos/acme/termkit/contents"] = (
            200,
            [{"name": "README.md"}, {"name": "README.zh-CN.md"}],
        )
        with mock.patch.object(
            audit_mod, "api", side_effect=make_api_router(with_zh_responses)
        ):
            present_row = audit_mod.audit(repo, check_zh_readme=True)
        self.assertEqual(present_row["consider"], [])

        profile_repo = make_repo(name="acme", owner="acme", topics=[], uses_custom_og=False)
        profile_responses = {
            "repos/acme/acme/contents": (200, [{"name": "README.md"}]),
            "repos/acme/acme/readme": (200, {"name": "README.md"}),
            "repos/acme/acme": base_responses["repos/acme/termkit"],
            "repos/acme/acme/private-vulnerability-reporting": (200, {"enabled": True}),
        }
        with mock.patch.object(
            audit_mod, "api", side_effect=make_api_router(profile_responses)
        ):
            profile_row = audit_mod.audit(profile_repo, check_zh_readme=True)
        self.assertEqual(profile_row["must"], [])
        self.assertEqual(profile_row["consider"], [])

    def test_private_repo_skips_public_security_checks(self):
        repo = make_repo(visibility="PRIVATE")
        responses = {
            "repos/acme/termkit/contents": (200, [{"name": "README.md"}]),
            "repos/acme/termkit/readme": (200, {"name": "README.md"}),
            "repos/acme/termkit": (
                200,
                {"has_pages": False, "permissions": {"admin": True}},
            ),
        }
        with mock.patch.object(audit_mod, "api", side_effect=make_api_router(responses)):
            row = audit_mod.audit(repo)

        self.assertEqual(row["visibility"], "private")
        self.assertEqual(row["must"], [])
        self.assertEqual(row["consider"], [])
        self.assertEqual(row["unknown"], [])

    def test_public_repo_checks_security_and_private_vuln_reporting(self):
        repo = make_repo(visibility="PUBLIC")
        responses = {
            "repos/acme/termkit/contents": (200, [{"name": "README.md"}]),
            "repos/acme/termkit/readme": (200, {"name": "README.md"}),
            "repos/acme/termkit": (
                200,
                {
                    "has_pages": False,
                    "permissions": {"admin": True},
                    "security_and_analysis": {
                        "secret_scanning": {"status": "disabled"},
                        "secret_scanning_push_protection": {"status": "disabled"},
                    },
                },
            ),
            "repos/acme/termkit/private-vulnerability-reporting": (
                200,
                {"enabled": False},
            ),
        }
        with mock.patch.object(audit_mod, "api", side_effect=make_api_router(responses)):
            row = audit_mod.audit(repo)

        self.assertEqual(row["must"], ["secret scanning", "push protection"])
        self.assertEqual(row["consider"], ["private vulnerability reporting"])
        self.assertEqual(row["unknown"], [])

    def test_empty_repo_flags_empty_and_skips_file_calls(self):
        repo = make_repo(is_empty=True, license_info=None)
        repo["licenseInfo"] = None
        responses = {
            "repos/acme/termkit": (
                200,
                {
                    "has_pages": False,
                    "permissions": {"admin": True},
                    "security_and_analysis": {
                        "secret_scanning": {"status": "enabled"},
                        "secret_scanning_push_protection": {"status": "enabled"},
                    },
                },
            ),
            "repos/acme/termkit/private-vulnerability-reporting": (
                200,
                {"enabled": True},
            ),
        }
        with mock.patch.object(audit_mod, "api", side_effect=make_api_router(responses)):
            row = audit_mod.audit(repo)

        self.assertEqual(row["must"], ["content (empty repo)"])
        self.assertEqual(row["unknown"], [])

    def test_lockfile_dependabot_check_for_enabled_admin_off_and_non_admin(self):
        repo = make_repo()

        def run_case(admin_flag, alert_status):
            responses = {
                "repos/acme/termkit/contents": (
                    200,
                    [{"name": "README.md"}, {"name": "package-lock.json"}],
                ),
                "repos/acme/termkit/readme": (200, {"name": "README.md"}),
                "repos/acme/termkit": (
                    200,
                    {
                        "has_pages": False,
                        "permissions": {"admin": admin_flag},
                        "security_and_analysis": {
                            "secret_scanning": {"status": "enabled"},
                            "secret_scanning_push_protection": {"status": "enabled"},
                        },
                    },
                ),
                "repos/acme/termkit/private-vulnerability-reporting": (
                    200,
                    {"enabled": True},
                ),
                "repos/acme/termkit/vulnerability-alerts": (alert_status, None),
            }
            with mock.patch.object(
                audit_mod, "api", side_effect=make_api_router(responses)
            ):
                return audit_mod.audit(repo)

        enabled_row = run_case(True, 200)
        self.assertEqual(enabled_row["consider"], [])
        self.assertEqual(enabled_row["unknown"], [])

        admin_off_row = run_case(True, 404)
        self.assertEqual(admin_off_row["consider"], ["Dependabot alerts"])
        self.assertEqual(admin_off_row["unknown"], [])

        non_admin_404_row = run_case(False, 404)
        self.assertEqual(non_admin_404_row["consider"], [])
        self.assertEqual(non_admin_404_row["unknown"], ["Dependabot alerts"])

        error_row = run_case(True, 500)
        self.assertEqual(error_row["unknown"], ["Dependabot alerts"])


class MainExitCodeTests(unittest.TestCase):
    def test_main_returns_0_on_clean_or_known_gaps_and_honors_flags(self):
        repo = make_repo()
        fake_gh = mock.Mock(return_value=(0, json.dumps(repo), ""))
        responses = {
            "repos/acme/termkit/contents": (200, [{"name": "README.md"}]),
            "repos/acme/termkit/readme": (200, {"name": "README.md"}),
            "repos/acme/termkit": (
                200,
                {
                    "has_pages": False,
                    "permissions": {"admin": True},
                    "security_and_analysis": {
                        "secret_scanning": {"status": "enabled"},
                        "secret_scanning_push_protection": {"status": "enabled"},
                    },
                },
            ),
            "repos/acme/termkit/private-vulnerability-reporting": (
                200,
                {"enabled": True},
            ),
        }
        buf = io.StringIO()
        with (
            mock.patch.object(audit_mod, "gh", fake_gh),
            mock.patch.object(audit_mod, "api", side_effect=make_api_router(responses)),
            redirect_stdout(buf),
        ):
            rc = audit_mod.main(["--repo", "acme/termkit", "--check-zh-readme", "--json"])

        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["consider"], ["README.zh-CN.md"])

    def test_main_returns_1_when_any_check_is_unknown(self):
        repo = make_repo()
        fake_gh = mock.Mock(return_value=(0, json.dumps(repo), ""))
        responses = {
            "repos/acme/termkit/contents": (500, None),
            "repos/acme/termkit": (500, None),
            "repos/acme/termkit/private-vulnerability-reporting": (500, None),
        }
        buf = io.StringIO()
        with (
            mock.patch.object(audit_mod, "gh", fake_gh),
            mock.patch.object(audit_mod, "api", side_effect=make_api_router(responses)),
            redirect_stdout(buf),
        ):
            rc = audit_mod.main(["--repo", "acme/termkit", "--json"])

        self.assertEqual(rc, 1)
        data = json.loads(buf.getvalue())
        self.assertIn("files", data[0]["unknown"])
        self.assertIn("repo settings", data[0]["unknown"])

    def test_main_returns_2_on_gh_auth_missing_or_repo_read_failure(self):
        err_buf = io.StringIO()
        with (
            mock.patch.object(audit_mod, "gh", side_effect=FileNotFoundError),
            redirect_stderr(err_buf),
        ):
            self.assertEqual(audit_mod.main([]), 2)
        self.assertIn("gh not found", err_buf.getvalue())

        err_buf = io.StringIO()
        with (
            mock.patch.object(audit_mod, "gh", return_value=(1, "", "not logged in")),
            redirect_stderr(err_buf),
        ):
            self.assertEqual(audit_mod.main([]), 2)
        self.assertIn("gh auth login", err_buf.getvalue())

        err_buf = io.StringIO()
        with (
            mock.patch.object(
                audit_mod, "gh", return_value=(1, "", "HTTP 404: Not Found")
            ),
            redirect_stderr(err_buf),
        ):
            self.assertEqual(audit_mod.main(["--repo", "acme/missing"]), 2)
        self.assertIn("Could not read repositories", err_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
