"""Installed Library metadata windows use saved and deleted chronology after reopening."""

import unittest
from datetime import UTC, datetime, timedelta

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_installation import InstallationRepository
from tests.test_connected_library import ConnectedLibraryFixture


class LibraryRecencyTests(ConnectedLibraryFixture, unittest.TestCase):
    def create_repository(self, path, _text):
        self.path = path.parent / "content" / path.name
        return self.reopen()

    def reopen(self):
        owner = InstallationRepository(self.path)
        owner.validate_startup()
        return owner.repository

    def change(self, product, command, **arguments):
        fields = dict(command=command, generation=self.generation(), arguments=arguments)
        if product == "Note":
            fields["product"] = product
        prepare = self.request("alice", "prepare", **fields)
        return self.request("alice", "execute", **fields, token=prepare["token"], confirmed=False)

    def test_saved_and_deleted_metadata_are_chronological_after_reopen(self):
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            with self.subTest(product=product):
                self.assert_recency(product, frame)

    def assert_recency(self, product, frame):
        instant = datetime(2026, 1, 1, tzinfo=UTC)
        self.repository.now = lambda: instant
        references = []
        for index in range(3):
            instant += timedelta(microseconds=1)
            result = self.change(
                product,
                "create",
                name=f"{product} {index}",
                category_id=SAVED_CATEGORY_ID,
                message=frame.to_data(),
            )
            references.append(result["references"][0])

        options = (
            {"product": product}
            if product == "Note"
            else {"presentation": True, "users_only": True}
        )

        def page(**query):
            return self.request(
                "alice", "items", **options, recent=True, include_details=True, limit=2, **query
            )

        ids = [identity for identity, _ in references]
        first = page()
        self.assertEqual([row["id"] for row in first["entries"]], ids[:0:-1])
        tail = page(cursor=first["next_cursor"])
        self.assertEqual([row["id"] for row in tail["entries"]], ids[:1])
        self.assertEqual(
            page(cursor=tail["previous_cursor"], backwards=True)["entries"], first["entries"]
        )
        with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
            page(trashed=True, cursor=first["next_cursor"])

        for identity, revision in reversed(references):
            instant += timedelta(seconds=1)
            self.change(product, "delete", identity=identity, revision=revision)
        self.repository = self.reopen()
        deleted = page(trashed=True)
        self.assertEqual([row["id"] for row in deleted["entries"]], ids[:2])
        self.assertEqual(
            deleted["entries"][0]["deleted_utc"], instant.isoformat().replace("+00:00", "Z")
        )
        self.assertEqual(
            [row["id"] for row in page(trashed=True, cursor=deleted["next_cursor"])["entries"]],
            ids[2:],
        )
        self.assertTrue(all("message" not in row for row in deleted["entries"]))


if __name__ == "__main__":
    unittest.main()
