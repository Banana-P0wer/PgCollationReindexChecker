from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path

from pgcollcheck.cli import buildParser, main, reportScope
from pgcollcheck.models import TargetVersions, VERDICT_OK, VERDICT_REINDEX_BY_VERSION
from pgcollcheck.reports import formatScanTable, writeReindexPlan, writeScanReport
from pgcollcheck.scanner import buildScanResults


class ForecastScanResultTest(unittest.TestCase):
    def testTargetLibcVersionCanForecastReindex(self) -> None:
        result = buildScanResults(
            [
                row(
                    effectiveProvider="c",
                    storedVersion="2.39",
                    actualVersion="2.39",
                )
            ],
            TargetVersions(libc="2.40"),
        )[0]

        self.assertEqual(result.decision, VERDICT_REINDEX_BY_VERSION)
        dependency = result.dependencies[0]
        self.assertEqual(dependency.targetVersion, "2.40")
        self.assertEqual(dependency.comparisonVersion, "2.40")
        self.assertEqual(dependency.comparisonSource, "target")

    def testUnversionedCollationsStayUnversionedInForecast(self) -> None:
        result = buildScanResults(
            [
                row(
                    effectiveProvider="c",
                    storedVersion=None,
                    actualVersion=None,
                    collationName="C",
                )
            ],
            TargetVersions(libc="2.40"),
        )[0]

        self.assertEqual(result.decision, VERDICT_OK)
        dependency = result.dependencies[0]
        self.assertIsNone(dependency.targetVersion)
        self.assertIsNone(dependency.comparisonVersion)
        self.assertEqual(dependency.comparisonSource, "actual")

    def testProvidersWithoutTargetsUseActualVersion(self) -> None:
        result = buildScanResults(
            [
                row(
                    effectiveProvider="i",
                    storedVersion="153.121",
                    actualVersion="153.121",
                )
            ],
            TargetVersions(libc="2.40"),
        )[0]

        self.assertEqual(result.decision, VERDICT_OK)
        dependency = result.dependencies[0]
        self.assertIsNone(dependency.targetVersion)
        self.assertEqual(dependency.comparisonVersion, "153.121")
        self.assertEqual(dependency.comparisonSource, "actual")

    def testForecastCommandRequiresAtLeastOneTargetVersion(self) -> None:
        self.assertForecastError(["forecast", "--database", "testdb"])

    def testForecastProviderMustMatchTargetVersion(self) -> None:
        self.assertForecastError(
            [
                "forecast",
                "--database",
                "testdb",
                "--provider",
                "libc",
                "--target-icu-version",
                "153.122",
            ]
        )
        self.assertForecastError(
            [
                "forecast",
                "--database",
                "testdb",
                "--provider",
                "builtin",
                "--target-libc-version",
                "2.40",
            ]
        )

    def assertForecastError(self, argv: list[str]) -> None:
        with redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as exc:
                main(argv)

        self.assertEqual(exc.exception.code, 2)

    def testForecastScopeIncludesTargetVersions(self) -> None:
        parser = buildParser()
        args = parser.parse_args(
            [
                "forecast",
                "--database",
                "testdb",
                "--target-libc-version",
                "2.40",
                "--target-icu-version",
                "153.122",
            ]
        )

        scope = reportScope(args, ["testdb"])

        self.assertEqual(scope["target_versions"], {"libc": "2.40", "icu": "153.122"})
        self.assertFalse(hasattr(args, "mode"))

    def testForecastParserAcceptsSqlOutput(self) -> None:
        parser = buildParser()
        args = parser.parse_args(
            [
                "forecast",
                "--database",
                "testdb",
                "--target-libc-version",
                "2.40",
                "--sql-output",
                "forecast.sql",
            ]
        )

        self.assertEqual(args.sqlOutput, "forecast.sql")

    def testForecastJsonReportUsesForecastCommand(self) -> None:
        result = buildScanResults(
            [
                row(
                    effectiveProvider="c",
                    storedVersion="2.39",
                    actualVersion="2.39",
                )
            ],
            TargetVersions(libc="2.40"),
        )[0]

        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir) / "forecast.json"
            writeScanReport([result], "json", str(output), command="forecast")
            payload = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(payload["command"], "forecast")
        dependency = payload["results"][0]["dependencies"][0]
        self.assertEqual(dependency["target_version"], "2.40")
        self.assertEqual(dependency["comparison_version"], "2.40")
        self.assertEqual(dependency["comparison_source"], "target")

    def testForecastTableMarksTargetComparison(self) -> None:
        result = buildScanResults(
            [
                row(
                    effectiveProvider="c",
                    storedVersion="2.39",
                    actualVersion="2.39",
                )
            ],
            TargetVersions(libc="2.40"),
        )[0]

        text = formatScanTable([result], command="forecast")

        self.assertIn("2.39->2.40/TARGET/VERSION_MISMATCH", text)

    def testForecastReindexPlanHasForecastHeader(self) -> None:
        result = buildScanResults(
            [
                row(
                    effectiveProvider="c",
                    storedVersion="2.39",
                    actualVersion="2.39",
                )
            ],
            TargetVersions(libc="2.40"),
        )[0]

        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir) / "forecast.sql"
            writeReindexPlan([result], str(output), planKind="forecast")
            text = output.read_text(encoding="utf-8")

        self.assertIn("-- Generated by pgcollcheck forecast.", text)
        self.assertIn("-- Run these commands after the target collation provider upgrade.", text)
        self.assertIn("REINDEX INDEX CONCURRENTLY public.sample_name_idx;", text)


def row(
    effectiveProvider: str,
    storedVersion: str | None,
    actualVersion: str | None,
    collationName: str = "en_US.utf8",
) -> dict[str, object]:
    return {
        "database_name": "testdb",
        "index_oid": 1,
        "index_schema": "public",
        "index_name": "sample_name_idx",
        "table_schema": "public",
        "table_name": "sample",
        "access_method": "btree",
        "index_size_bytes": 8192,
        "is_unique": False,
        "is_valid": True,
        "is_ready": True,
        "key_position": 1,
        "key_name": "name",
        "key_type": "text",
        "key_expression": "name",
        "opclass_name": "text_ops",
        "dependency_source": "index_key",
        "collation_oid": 100,
        "collation_schema": "pg_catalog",
        "collation_name": collationName,
        "collation_provider": effectiveProvider,
        "effective_provider": effectiveProvider,
        "stored_version": storedVersion,
        "actual_version": actualVersion,
        "version_source": "pg_collation.collversion",
        "index_definition": "",
        "reindex_sql": "REINDEX INDEX CONCURRENTLY public.sample_name_idx;",
        "refresh_sql": "ALTER COLLATION pg_catalog.en_US.utf8 REFRESH VERSION;",
    }


if __name__ == "__main__":
    unittest.main()
