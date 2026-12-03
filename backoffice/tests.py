from io import BytesIO, StringIO
import zipfile
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import Application, InterviewQuestion, MemberPreferences, Notification
from .notifications import queue_notifications


class InterviewQuestionTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_superuser("question-owner", "owner@example.com", "password")
        self.client.force_login(self.owner)
        self.add_url = reverse("admin:backoffice_interviewquestion_add")

    @staticmethod
    def pdf(name="questions.pdf", content=b"%PDF-1.7\nquestions"):
        return SimpleUploadedFile(name, content, content_type="application/pdf")

    def test_create_edit_and_download_private_document(self):
        response = self.client.post(self.add_url, {
            "employer": "Example Employer",
            "interview_date": "2026-11-24",
            "document": self.pdf(),
            "_save": "Save",
        })
        self.assertEqual(response.status_code, 302)
        question = InterviewQuestion.objects.get()
        self.assertEqual(question.filename, "questions.pdf")
        self.assertEqual(question.content, b"%PDF-1.7\nquestions")
        dashboard = self.client.get(reverse("admin:index"))
        self.assertContains(dashboard, "Example Employer")
        self.assertContains(dashboard, "data-interview-question-preview")
        self.assertContains(
            self.client.get(reverse("admin:backoffice_interviewquestion_changelist")),
            "data-interview-question-preview",
        )

        download = self.client.get(reverse("admin:interview_question_document", args=[question.pk]))
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.content, question.content)
        self.assertIn("attachment", download["Content-Disposition"])
        preview = self.client.get(reverse("admin:interview_question_preview", args=[question.pk]))
        self.assertEqual(preview["Content-Type"], "application/pdf")
        self.assertEqual(preview.content, question.content)
        self.assertIn("inline", preview["Content-Disposition"])

        change_url = reverse("admin:backoffice_interviewquestion_change", args=[question.pk])
        response = self.client.post(change_url, {
            "employer": "Updated Employer",
            "interview_date": "2026-11-25",
            "_save": "Save",
        })
        self.assertEqual(response.status_code, 302)
        question.refresh_from_db()
        self.assertEqual(question.employer, "Updated Employer")
        self.assertEqual(question.content, b"%PDF-1.7\nquestions")

    def test_reject_invalid_document_and_require_document_on_add(self):
        fields = {"employer": "Example", "interview_date": "2026-11-24", "_save": "Save"}
        response = self.client.post(self.add_url, fields)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This field is required")
        response = self.client.post(self.add_url, {
            **fields,
            "document": SimpleUploadedFile("questions.pdf", b"not a PDF"),
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose a valid PDF or DOCX")
        self.assertEqual(InterviewQuestion.objects.count(), 0)

    def test_accept_docx_and_reject_oversized_file(self):
        docx_content = self.docx_file()
        response = self.client.post(self.add_url, {
            "employer": "Example",
            "interview_date": "2026-11-24",
            "document": SimpleUploadedFile("questions.docx", docx_content),
            "_save": "Save",
        })
        self.assertEqual(response.status_code, 302)
        question = InterviewQuestion.objects.get()
        self.assertEqual(question.filename, "questions.docx")
        self.assertEqual(question.content, docx_content)

        response = self.client.post(self.add_url, {
            "employer": "Another Employer",
            "interview_date": "2026-11-25",
            "document": SimpleUploadedFile("large.pdf", b"%PDF-" + b"x" * (5 * 1024 * 1024)),
            "_save": "Save",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose a valid PDF or DOCX")
        self.assertEqual(InterviewQuestion.objects.count(), 1)

    def test_docx_preview_renders_read_only_html(self):
        question = InterviewQuestion.objects.create(
            employer="Example", interview_date="2026-11-24",
            filename="questions.docx", content=self.docx_file(),
        )
        response = self.client.get(reverse("admin:interview_question_preview", args=[question.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/html; charset=utf-8")
        self.assertContains(response, "Read this interview question")
        self.assertIn("default-src 'none'", response["Content-Security-Policy"])
        self.assertContains(
            self.client.get(reverse("admin:backoffice_interviewquestion_changelist")),
            'sandbox=""',
        )

    def test_broken_docx_preview_shows_an_error(self):
        question = InterviewQuestion.objects.create(
            employer="Example", interview_date="2026-11-24",
            filename="questions.docx", content=b"PK\x03\x04broken",
        )
        response = self.client.get(reverse("admin:interview_question_preview", args=[question.pk]))
        self.assertEqual(response.status_code, 422)
        self.assertContains(response, "This DOCX file is invalid", status_code=422)

    def test_download_requires_interview_question_permission(self):
        question = InterviewQuestion.objects.create(
            employer="Example", interview_date="2026-11-24",
            filename="questions.pdf", content=b"%PDF-1.7\nquestions",
        )
        staff = get_user_model().objects.create_user("question-staff", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(
            self.client.get(reverse("admin:interview_question_document", args=[question.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("admin:interview_question_preview", args=[question.pk])).status_code,
            404,
        )

    @staticmethod
    def docx_file():
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(
                "[Content_Types].xml",
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                '<Default Extension="xml" ContentType="application/xml"/>'
                '<Override PartName="/word/document.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                "</Types>",
            )
            archive.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body><w:p><w:r><w:t>Read this interview question</w:t></w:r></w:p>"
                "<w:sectPr/></w:body></w:document>",
            )
        return buffer.getvalue()


class ApplicationSalaryTests(TestCase):
    def test_salary_add_edit_and_detail_external_links(self):
        owner = get_user_model().objects.create_superuser("salary-owner")
        self.client.force_login(owner)
        fields = {
            "role": "Support Analyst", "company": "Example",
            "stage": Application.Stage.APPLIED,
            "posting_url": "https://example.com/jobs/1",
            "company_website": "https://example.com/",
        }
        add_url = reverse("admin:backoffice_application_add")
        self.assertContains(self.client.get(add_url), 'name="salary_offered"')
        salary = "€55,000–€60,000 per year"
        response = self.client.post(add_url, {**fields, "salary_offered": salary, "_save": "Save"})
        self.assertEqual(response.status_code, 302)
        application = Application.objects.get()
        self.assertEqual(application.salary_offered, salary)
        detail_url = reverse("admin:application_detail", args=[application.pk])
        detail = self.client.get(detail_url)
        self.assertContains(detail, salary)
        for url, label in ((fields["posting_url"], "Open posting"), (fields["company_website"], "Open website")):
            self.assertContains(detail, f'<a href="{url}" target="_blank" rel="noopener noreferrer">{label}</a>', html=True)
        change_url = reverse("admin:backoffice_application_change", args=[application.pk])
        self.assertContains(self.client.get(change_url), 'name="salary_offered"')
        self.assertContains(detail, '<span aria-hidden="true">€</span> Salary offered', html=True)
        for value in ("€35 per hour", ""):
            response = self.client.post(change_url, {**fields, "salary_offered": value, "_save": "Save"})
            self.assertEqual(response.status_code, 302)
            application.refresh_from_db()
            self.assertEqual(application.salary_offered, value)
        self.assertContains(self.client.get(detail_url), '<dd>—</dd>', html=True)


class ApplicationNotesTests(TestCase):
    def test_long_unicode_notes_are_saved_in_full_on_add_and_edit(self):
        owner = get_user_model().objects.create_superuser("notes-owner")
        self.client.force_login(owner)
        notes = " ".join(["Café", "résumé", "確認", "📌"] * 500)
        fields = {"role": "Support Analyst", "company": "Example", "stage": Application.Stage.APPLIED}

        response = self.client.post(reverse("admin:backoffice_application_add"), {
            **fields, "notes": notes, "_save": "Save",
        })
        self.assertEqual(response.status_code, 302)
        application = Application.objects.get()
        self.assertEqual(application.notes, notes)

        edited_notes = "Updated\n\n" + notes
        change_url = reverse("admin:backoffice_application_change", args=[application.pk])
        response = self.client.post(change_url, {
            **fields, "notes": edited_notes, "_continue": "Save and continue editing",
        }, follow=True)
        self.assertRedirects(response, change_url)
        application.refresh_from_db()
        self.assertEqual(application.notes, edited_notes)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", ADMIN_NOTIFICATION_EMAIL="")
class NotificationTests(TestCase):
    def setUp(self):
        self.member = get_user_model().objects.create_user("member", email="member@example.com", is_staff=True)
        MemberPreferences.objects.create(user=self.member, new_jobs=True)
        self.application = Application.objects.create(role="Engineer", company="Example")

    def test_new_job_and_preferences(self):
        queue_notifications(self.application, None)
        call_command("send_interview_emails")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.member.email])
        call_command("send_interview_emails")
        self.assertEqual(len(mail.outbox), 1)

    def test_partial_failure_retries_only_failed_recipient(self):
        other = get_user_model().objects.create_user("other", email="other@example.com", is_staff=True)
        MemberPreferences.objects.create(user=other, new_jobs=True)
        queue_notifications(self.application, None)
        def send(subject, body, sender, recipients):
            if recipients == [other.email]: raise OSError("SMTP unavailable")
            return 1
        with patch("backoffice.management.commands.send_interview_emails.send_mail", side_effect=send):
            with self.assertRaises(CommandError): call_command("send_interview_emails")
        call_command("send_interview_emails")
        self.assertEqual([m.to for m in mail.outbox], [[other.email]])

    def test_unsubscribed_and_inactive_members(self):
        self.member.is_active = False
        self.member.save()
        queue_notifications(self.application, None)
        call_command("send_interview_emails")
        self.assertEqual(len(mail.outbox), 0)

    def test_update_categories(self):
        previous = Application.objects.get(pk=self.application.pk)
        self.application.stage = Application.Stage.FIRST
        self.application.interview_details = "Video call"
        queue_notifications(self.application, previous)
        self.assertEqual(set(Notification.objects.values_list("category", flat=True)), {"application_updates", "interviews"})

    def test_dashboard_links_and_member_access(self):
        admin = get_user_model().objects.create_superuser("owner", "owner@example.com", "password")
        self.client.force_login(admin)
        response = self.client.get(reverse("admin:index"))
        self.assertContains(response, reverse("admin:backoffice_visitor_changelist"))
        self.assertContains(response, "stage__in=")
        self.assertContains(response, 'class="dashboard-metrics"')
        self.assertContains(response, 'class="dashboard-locations"')
        self.assertNotContains(response, "dashboard-widgets")
        self.assertNotContains(response, "Move widget")
        self.assertNotContains(response, "Reset widget layout")
        self.assertContains(response, 'aria-label="View all applications"')
        active = self.client.get(response.context["active_url"])
        self.assertEqual(active.status_code, 200)
        self.assertContains(active, self.application.role)
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("admin:auth_user_changelist")).status_code, 403)


from .models import Visitor
from .geolocation import public_ip
from django.test import RequestFactory

class VisitorAnalyticsTests(TestCase):
    def test_decline_does_not_collect_ip(self):
        self.client.post(reverse("visitor_analytics"), {"choice": "decline"}, REMOTE_ADDR="8.8.8.8")
        self.assertEqual(Visitor.objects.count(), 0)

    @patch("backoffice.analytics.locate", return_value=("GB", "England"))
    def test_consent_tracks_ip_and_repeat_visits(self, locate):
        for _ in range(2):
            self.assertEqual(self.client.post(reverse("visitor_analytics"), {"choice": "allow"}, REMOTE_ADDR="8.8.8.8").status_code, 200)
        visitor = Visitor.objects.get()
        self.assertEqual(visitor.ip_address, "8.8.8.8")
        self.assertEqual(visitor.country, "GB")
        self.assertEqual(visitor.visits, 2)
        self.assertIsNotNone(visitor.last_seen)

    @override_settings(TRUST_GEO_HEADERS=False)
    def test_untrusted_headers_and_private_ip(self):
        request = RequestFactory().get("/", REMOTE_ADDR="8.8.8.8", HTTP_CF_CONNECTING_IP="1.1.1.1")
        self.assertEqual(public_ip(request), "8.8.8.8")
        request.META["REMOTE_ADDR"] = "127.0.0.1"
        self.assertIsNone(public_ip(request))

    @override_settings(TRUST_GEO_HEADERS=True)
    def test_trusted_proxy(self):
        request = RequestFactory().get("/", REMOTE_ADDR="127.0.0.1", HTTP_CF_CONNECTING_IP="1.1.1.1")
        self.assertEqual(public_ip(request), "1.1.1.1")

    def test_map_counts_and_permissions(self):
        for i in range(5): Visitor.objects.create(identifier=str(i), country="GB")
        owner = get_user_model().objects.create_superuser("map-owner", "owner@example.com", "password")
        self.client.force_login(owner)
        response = self.client.get(reverse("admin:visitor_map_data"))
        self.assertEqual(response.json()["countries"], [{"country": "GB", "visitors": 5, "visits": 5}])
        self.assertNotIn("ip_address", response.content.decode())
        self.assertContains(self.client.get(reverse("admin:visitor_map")), 'id="world-map"')
        staff = get_user_model().objects.create_user("map-staff", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse("admin:visitor_map_data")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:visitor_map")).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("admin:visitor_map_data")).status_code, 302)


class CountryLookupTests(TestCase):
    @override_settings(GEOIP_DATABASE_PATH="test.mmdb")
    def test_country_database_lookup(self):
        from .geolocation import locate
        with patch("maxminddb.open_database") as database:
            database.return_value.__enter__.return_value.get.return_value = {"country": {"iso_code": "IE"}}
            self.assertEqual(locate("51.186.246.23"), ("IE", ""))

    @override_settings(GEOIP_DATABASE_PATH="test.mmdb")
    def test_missing_database_does_not_break_consent(self):
        from .geolocation import locate
        with patch("maxminddb.open_database", side_effect=FileNotFoundError):
            self.assertEqual(locate("51.186.246.23"), ("", ""))

    @patch("backoffice.management.commands.resolve_visitor_countries.Path")
    @patch("backoffice.management.commands.resolve_visitor_countries.locate", return_value=("IE", ""))
    def test_backfill_preserves_visits_and_known_countries(self, locate, path):
        visitor = Visitor.objects.create(identifier="unknown-ie", ip_address="51.186.246.23", visits=3)
        known = Visitor.objects.create(identifier="known-gb", ip_address="1.1.1.1", country="GB")
        call_command("resolve_visitor_countries", stdout=StringIO())
        visitor.refresh_from_db(); known.refresh_from_db()
        self.assertEqual((visitor.country, visitor.visits), ("IE", 3))
        self.assertEqual(known.country, "GB")


from datetime import timedelta

class UpcomingInterviewTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_superuser("interview-owner", "owner@example.com", "password")
        self.client.force_login(self.owner)

    def test_all_future_open_interviews_in_order(self):
        now = timezone.now()
        apps = []
        for days in [5, 1, 3, 7]:
            apps.append(Application.objects.create(role=f"Engineer {days}", company=f"Employer {days}",
                stage=Application.Stage.SECOND, work_arrangement=Application.WorkArrangement.HYBRID,
                interview_at=now + timedelta(days=days)))
        Application.objects.create(role="Past", company="Past", interview_at=now-timedelta(hours=1))
        Application.objects.create(role="Closed", company="Closed", stage=Application.Stage.REJECTED,
            interview_at=now+timedelta(hours=1))
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(
            [app.role for app in response.context["upcoming_interviews"]],
            ["Engineer 1", "Engineer 3", "Engineer 5", "Engineer 7"],
        )
        self.assertContains(response, "Second round")
        self.assertContains(response, "Hybrid")
        for app in apps:
            self.assertContains(response, reverse("admin:application_detail", args=[app.pk]))
        self.assertContains(response, 'class="interview-relative"')
        self.assertContains(response, "Europe/Dublin")
        self.assertContains(response, 'class="dashboard-metrics"')

    def test_empty_and_permission_states(self):
        response = self.client.get(reverse("admin:index"))
        self.assertContains(response, "No upcoming interviews scheduled")
        staff = get_user_model().objects.create_user("no-interview-access", is_staff=True)
        self.client.force_login(staff)
        response = self.client.get(reverse("admin:index"))
        self.assertNotContains(response, 'id="upcoming-title"')
