from __future__ import annotations

import unittest

from pgcollcheck.models import TargetVersions, VERDICT_OK, VERDICT_REINDEX_BY_VERSION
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
