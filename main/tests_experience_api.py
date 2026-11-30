
import uuid

from django.contrib.auth.models import Group, User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from main.models import Experience


class ExperienceAPITest(APITestCase):
    """Pengujian REST API Experience untuk empat peran."""

    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="owner",
            password="test-password",
            email="owner@example.com",
        )

        self.regular = User.objects.create_user(
            username="regular",
            password="test-password",
        )

        self.editor = User.objects.create_user(
            username="editor",
            password="test-password",
        )
        self.editor.groups.add(
            Group.objects.create(name="Editor")
        )

        self.experience = Experience.objects.create(
            title="Mentor Agama",
            description="Membimbing mahasiswa baru",
            category="volunteer",
        )

        self.list_url = reverse("api:experience-list")
        self.detail_url = reverse(
            "api:experience-detail",
            args=[self.experience.pk],
        )
        self.star_url = reverse(
            "api:experience-star",
            args=[self.experience.pk],
        )

        self.payload = {
            "title": "Research Assistant",
            "description": "Meneliti data pendidikan",
            "category": "research",
        }

    def authenticate_with_token(self, user):
        response = self.client.post(
            reverse("api:api_token_auth"),
            {"username": user.username, "password": "test-password"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        token = response.data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        return token

    def test_public_list_detail_search(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        item = response.data[0]
        self.assertEqual(item["id"], str(self.experience.pk))
        self.assertEqual(item["category"], "volunteer")
        self.assertEqual(item["category_display"], "Volunteer")
        self.assertIsNotNone(item["started_at"])
        self.assertIsNone(item["ended_at"])
        self.assertIsNone(item["thumbnail"])
        self.assertTrue(item["is_ongoing"])
        self.assertEqual(item["star_count"], 0)
        self.assertFalse(item["is_starred"])
        self.assertEqual(item["starred_by_names"], [])

        detail = self.client.get(self.detail_url)
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data, item)

        response = self.client.get(
            self.list_url, {"title": "MENTOR"}
        )
        self.assertEqual(len(response.data), 1)

        response = self.client.get(
            self.list_url, {"title": "XYZ"}
        )
        self.assertEqual(response.data, [])

    def test_guest_and_regular_cannot_write(self):
        for user, expected_status in (
            (None, status.HTTP_401_UNAUTHORIZED),
            (self.regular, status.HTTP_403_FORBIDDEN),
        ):
            with self.subTest(user=str(user)):
                if user is not None:
                    self.authenticate_with_token(user)

                response = self.client.post(
                    self.list_url, self.payload, format="json"
                )
                self.assertEqual(response.status_code, expected_status)

                response = self.client.patch(
                    self.detail_url,
                    {"title": "Changed"},
                    format="json",
                )
                self.assertEqual(response.status_code, expected_status)

                response = self.client.delete(self.detail_url)
                self.assertEqual(response.status_code, expected_status)

        self.assertEqual(Experience.objects.count(), 1)
        self.experience.refresh_from_db()
        self.assertEqual(self.experience.title, "Mentor Agama")

    def test_invalid_and_revoked_tokens_cannot_write(self):
        revoked = self.authenticate_with_token(self.owner)
        response = self.client.post(reverse("api:api_logout"))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        for token_state, token in (("invalid", "invalid-token"), ("revoked", revoked)):
            with self.subTest(token_state=token_state):
                self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
                create_response = self.client.post(self.list_url, self.payload, format="json")
                edit_response = self.client.patch(
                    self.detail_url, {"title": "Changed"}, format="json",
                )
                for response in (create_response, edit_response):
                    self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
                    self.assertEqual(response.headers["WWW-Authenticate"], "Token")

        self.assertEqual(Experience.objects.count(), 1)
        self.experience.refresh_from_db()
        self.assertEqual(self.experience.title, "Mentor Agama")

    def test_editor_can_edit_but_not_create_or_delete(self):
        self.authenticate_with_token(self.editor)

        response = self.client.patch(
            self.detail_url,
            {"title": "<b>Edited</b>"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.experience.refresh_from_db()
        self.assertEqual(self.experience.title, "Edited")

        response = self.client.post(
            self.list_url, self.payload, format="json"
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, 403)

    def test_superuser_can_create_update_delete(self):
        self.authenticate_with_token(self.owner)

        response = self.client.post(
            self.list_url,
            {**self.payload, "thumbnail": None, "ended_at": None},
            format="json",
        )
        self.assertEqual(response.status_code, 201)

        created_id = response.data["id"]
        created_url = reverse(
            "api:experience-detail",
            args=[created_id],
        )

        created = Experience.objects.get(pk=created_id)
        self.assertEqual(created.title, self.payload["title"])
        self.assertEqual(created.description, self.payload["description"])
        self.assertEqual(created.category, self.payload["category"])
        self.assertIsNone(created.thumbnail)
        self.assertIsNone(created.ended_at)

        response = self.client.put(
            created_url,
            {**self.payload, "title": "Updated"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            Experience.objects.get(pk=created_id).title,
            "Updated",
        )

        response = self.client.delete(created_url)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(
            Experience.objects.filter(pk=created_id).exists()
        )

    def test_validation_and_read_only_fields(self):
        self.client.force_authenticate(user=self.owner)

        for changes, field in [
            ({"title": "<b></b>"}, "title"),
            ({"description": "<i> </i>"}, "description"),
        ]:
            response = self.client.post(
                self.list_url,
                {**self.payload, **changes},
                format="json",
            )
            self.assertEqual(response.status_code, 400)
            self.assertIn(field, response.data)

        forged_id = str(uuid.uuid4())
        response = self.client.post(
            self.list_url,
            {
                **self.payload,
                "id": forged_id,
                "title": "<b>Clean</b>",
                "category_display": "Forged",
                "started_at": "2000-01-01T00:00:00Z",
                "star_count": 100,
                "is_starred": True,
                "starred_by": [self.regular.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertNotEqual(response.data["id"], forged_id)
        self.assertEqual(response.data["title"], "Clean")
        self.assertEqual(response.data["category_display"], "Research")
        self.assertNotEqual(response.data["started_at"], "2000-01-01T00:00:00Z")
        self.assertEqual(response.data["star_count"], 0)
        self.assertFalse(response.data["is_starred"])

        created = Experience.objects.get(
            pk=response.data["id"]
        )
        self.assertFalse(created.starred_by.exists())

    def test_star_requires_login_and_toggles(self):
        response = self.client.post(self.star_url)
        self.assertEqual(response.status_code, 403)

        self.client.force_authenticate(user=self.regular)

        response = self.client.post(self.star_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["is_starred"])
        self.assertEqual(response.data["star_count"], 1)

        self.assertTrue(
            self.experience.starred_by.filter(
                pk=self.regular.pk
            ).exists()
        )

        response = self.client.post(self.star_url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["is_starred"])
        self.assertEqual(response.data["star_count"], 0)

    def test_missing_experience_and_wrong_method(self):
        missing_url = reverse(
            "api:experience-detail",
            args=[uuid.uuid4()],
        )

        self.assertEqual(
            self.client.get(missing_url).status_code, 404
        )

        self.client.force_authenticate(user=self.owner)
        self.assertEqual(
            self.client.delete(self.list_url).status_code, 405
        )

    def test_session_without_csrf_is_rejected(self):
        client = APIClient(enforce_csrf_checks=True)

        self.assertTrue(
            client.login(
                username="owner",
                password="test-password",
            )
        )

        response = client.post(
            self.list_url, self.payload, format="json"
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Experience.objects.count(), 1)

    def test_session_with_csrf_succeeds(self):
        client = APIClient(enforce_csrf_checks=True)

        self.assertTrue(
            client.login(
                username="owner",
                password="test-password",
            )
        )

        page = client.get(
            self.list_url,
            HTTP_ACCEPT="text/html",
        )
        self.assertEqual(page.status_code, 200)

        token = client.cookies["csrftoken"].value

        response = client.post(
            self.list_url,
            self.payload,
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Experience.objects.count(), 2)

    
    def test_category_filter_and_combined_search(self):
        Experience.objects.create(
            title="Data Research",
            description="Penelitian pendidikan",
            category="research",
        )

        response = self.client.get(
            self.list_url,
            {
                "category": "research",
                "title": "data",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["title"],
            "Data Research",
        )

        invalid = self.client.get(
            self.list_url,
            {"category": "invalid-category"},
        )

        self.assertEqual(invalid.status_code, 400)

    def test_sorting_and_invalid_ordering(self):
        Experience.objects.create(
            title="Zeta Experience",
            description="Contoh pengalaman Z",
            category="research",
        )

        Experience.objects.create(
            title="Alpha Experience",
            description="Contoh pengalaman A",
            category="volunteer",
        )

        response = self.client.get(
            self.list_url,
            {"ordering": "title_asc"},
        )

        self.assertEqual(response.status_code, 200)

        titles = [
            item["title"]
            for item in response.data
        ]

        self.assertEqual(
            titles,
            sorted(titles, key=str.casefold),
        )

        invalid = self.client.get(
            self.list_url,
            {"ordering": "invalid-order"},
        )

        self.assertEqual(invalid.status_code, 400)
