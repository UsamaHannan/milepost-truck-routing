import logging

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from routing.services.errors import RoutingError
from routing.services.plan import build_plan

logger = logging.getLogger(__name__)


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok"})


class PlanView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            result = build_plan(request.data)
        except RoutingError as exc:
            return Response({"error": exc.message}, status=exc.status)
        except Exception:
            logger.exception("plan failed")
            return Response({"error": "The route could not be scored."}, status=500)
        return Response(result)
