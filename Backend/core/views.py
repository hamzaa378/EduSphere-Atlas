from django.conf import settings
from accounts.permissions import IsAdmin
from rest_framework.response import Response
from rest_framework.views import APIView
from edusphere.version import (
    APP_NAME,
    VERSION,
    COMMIT,
    DATABASE_SCHEMA,
)
from database.connection import oracle_connection


from administration.phase48_inventory import BASE_TABLES
from administration.phase69_schema import visible_schema

EXPECTED_TABLES = BASE_TABLES


class HealthView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        return Response({
            "status": "ok",
            "service": "edusphere-django-backend",
            "version": VERSION,
            "commit": COMMIT,
        })


class DatabaseHealthView(APIView):
    # Public health remains on /api/health/ without exposing table/schema data.
    permission_classes = [IsAdmin]

    def get(self, request):
        owner = settings.ORACLE_SCHEMA

        with oracle_connection() as conn:
            cursor = conn.cursor()

            try:
                cursor.execute("SELECT 1 FROM DUAL")
                ping = cursor.fetchone()[0]
                cursor.execute("SELECT TABLE_NAME FROM ALL_TABLES WHERE OWNER = ?", (owner,))
                visible = {row[0] for row in cursor.fetchall()}
            finally:
                cursor.close()
        flags = {'registration': bool(getattr(settings,'EDU41_REGISTRATION_ENABLED',False)),
                 'academic': bool(getattr(settings,'EDU45_ACADEMIC_ENABLED',False)),
                 'holds': bool(getattr(settings,'EDU47_HOLDS_ENABLED',False)), 'persistence':bool(getattr(settings,'EDU67_PERSISTENCE_ENABLED',False)), 'institutional':bool(getattr(settings,'EDU69_INSTITUTIONAL_ENABLED',False))}
        report = visible_schema(visible, flags)
        response = Response({
            "status": "ok" if ping == 1 and report['status']=='PASS' else "degraded",
            "oracle_connected": ping == 1,
            "schema": owner,
            "expected_tables": len(EXPECTED_TABLES),
            "visible_tables": len(visible & EXPECTED_TABLES),
            "missing_tables": report['missing_baseline_tables'],
            "schema_visibility": report,
        })
        response['Cache-Control']='no-store, private'
        return response

class VersionView(APIView):

    authentication_classes = []
    permission_classes = []

    def get(self, request):

        return Response(
            {
                "application": APP_NAME,
                "version": VERSION,
                "commit": COMMIT,
                "database_schema": DATABASE_SCHEMA,
            }
        )