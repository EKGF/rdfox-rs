"""Check the repository's thin caller of the shared public Pages publisher."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/grapharch.yml"
PUBLISHER = (
    "EKGF/grapharch/.github/workflows/publish-repository-pages.yml"
)


def block(text, key, indent=0):
    """Read a block mapping from this deliberately small YAML caller shape."""
    match = re.search(rf"(?m)^{' ' * indent}{re.escape(key)}:[ \t]*$", text)
    if match is None:
        return ""
    start = match.end()
    lines = text[start:].splitlines(keepends=True)
    result = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            current = len(line) - len(line.lstrip(" "))
            if current <= indent:
                break
        result.append(line)
    return "".join(result)


def values(text):
    """Extract scalar entries of a flat permissions mapping."""
    return dict(re.findall(r"(?m)^\s*([\w-]+):[ \t]*([^\s#]+)[ \t]*(?:#.*)?$", text))


def violations(text):
    """Validate only caller wiring; deployment guards belong to the callee."""
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    errors = []
    if values(block(text, "permissions")) != {"contents": "read"}:
        errors.append("workflow permissions must be read-only")
    jobs = block(text, "jobs")
    job_match = re.search(r"(?m)^( +)documentation:[ \t]*$", jobs)
    if job_match is None:
        return errors + ["missing shared documentation job"]
    indent = len(job_match.group(1))
    documentation = block(jobs, "documentation", indent)
    if not re.search(rf"(?m)^\s+uses:[ \t]*{re.escape(PUBLISHER)}@latest[ \t]*$", documentation):
        errors.append("documentation must use the latest GraphArch release of the shared publisher")
    if not re.search(r"(?m)^  schedule:[ \t]*\n\s+- cron:", text):
        errors.append("the site must rebuild daily to pick up the latest GraphArch release")
    if not re.search(r"(?m)^\s+needs:[ \t]*(publication-contract|\[publication-contract\])[ \t]*$", documentation):
        errors.append("documentation must depend on the caller contract")
    if not re.search(r"(?m)^\s+deploy:[ \t]*true[ \t]*$", documentation):
        errors.append("public Pages deployment must be enabled")
    permission_match = re.search(r"(?m)^( +)permissions:[ \t]*$", documentation)
    permissions = block(documentation, "permissions", len(permission_match.group(1))) if permission_match else ""
    if values(permissions) != {"contents": "read", "pages": "write", "id-token": "write"}:
        errors.append("documentation must delegate only the required permissions")
    if re.search(r"(?m)^\s+(steps|runs-on):", documentation):
        errors.append("documentation must not duplicate the shared publisher")
    contract = block(jobs, "publication-contract", indent)
    if not contract or "python3 scripts/test_grapharch_pages.py" not in contract:
        errors.append("read-only publication contract must execute these tests")
    contract_permissions = re.search(r"(?m)^( +)permissions:[ \t]*$", contract)
    if contract_permissions and values(block(contract, "permissions", len(contract_permissions.group(1)))) != {"contents": "read"}:
        errors.append("contract job must hold only read permissions")
    if re.search(r"actions/(deploy-pages|upload-pages-artifact|upload-artifact)@", text):
        errors.append("local artifact or Pages publisher must not replace the shared job")
    return errors


class PublicationContract(unittest.TestCase):
    def setUp(self):
        self.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_repository_uses_shared_public_pages_publisher(self):
        self.assertEqual(violations(self.workflow), [])

    def test_build_only_caller_is_rejected(self):
        self.assertTrue(violations(self.workflow.replace("deploy: true", "deploy: false")))

    def test_pinned_caller_is_rejected(self):
        for ref in ("main", "a" * 40, "v0.2.68"):
            self.assertTrue(violations(self.workflow.replace(PUBLISHER + "@latest", PUBLISHER + "@" + ref)))

    def test_caller_without_daily_schedule_is_rejected(self):
        self.assertTrue(violations(re.sub(r"(?m)^  schedule:\n.*\n", "", self.workflow)))

    def test_global_write_permissions_are_rejected(self):
        self.assertTrue(violations(self.workflow.replace("contents: read", "contents: write", 1)))

    def test_missing_delegated_pages_permission_is_rejected(self):
        self.assertTrue(violations(self.workflow.replace("pages: write", "pages: read")))

    def test_contract_dependency_cannot_be_removed(self):
        self.assertTrue(violations(self.workflow.replace("needs: publication-contract", "needs: ignored")))

    def test_local_publisher_cannot_be_added(self):
        self.assertTrue(violations(self.workflow + "\n  local-publisher:\n    steps:\n      - uses: actions/deploy-pages@v5\n"))

    def test_publisher_mentions_in_comments_are_not_deployments(self):
        self.assertEqual(violations(self.workflow + "\n# actions/deploy-pages@v5 lives in the callee\n"), [])

    def test_contract_cannot_gain_write_permissions(self):
        token = "contents: read"
        first = self.workflow.index(token)
        second = self.workflow.index(token, first + len(token))
        changed = self.workflow[:second] + self.workflow[second:].replace(token, "contents: write", 1)
        self.assertTrue(violations(changed))


if __name__ == "__main__":
    unittest.main()
