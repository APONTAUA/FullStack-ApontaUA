from fastapi import APIRouter

from backend.app.modules.academic.router import (
    anos_letivos_router,
    semestres_router,
    unidades_router,
)
from backend.app.modules.academic.router import router as academic_router
from backend.app.modules.academic.topicos.router import router as topicos_router
from backend.app.modules.auditoria.router import router as auditoria_router
from backend.app.modules.contributions.router import router as contributions_router
from backend.app.modules.health.router import router as health_router
from backend.app.modules.materials.router import router as materials_router
from backend.app.modules.representantes.router import router as representantes_router
from backend.app.modules.review_requests.router import router as review_requests_router
from backend.app.modules.suggestions.router import recebidas_router as sugestoes_recebidas_router
from backend.app.modules.suggestions.router import router as suggestions_router
from backend.app.modules.utilizadores.router import router as utilizadores_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(academic_router, tags=["academic"])
api_router.include_router(unidades_router, tags=["academic"])
api_router.include_router(anos_letivos_router, tags=["academic"])
api_router.include_router(semestres_router, tags=["academic"])
api_router.include_router(topicos_router, tags=["academic"])
api_router.include_router(materials_router, tags=["materials"])
api_router.include_router(utilizadores_router, tags=["utilizadores"])
api_router.include_router(contributions_router, tags=["contributions"])
api_router.include_router(auditoria_router, tags=["auditoria"])
api_router.include_router(representantes_router, tags=["utilizadores"])
api_router.include_router(suggestions_router, tags=["suggestions"])
api_router.include_router(sugestoes_recebidas_router, tags=["suggestions"])
api_router.include_router(review_requests_router, tags=["review-requests"])
