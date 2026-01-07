"""
FastAPI 메인 애플리케이션 (app.py)

DM 프로젝트와 동일한 구조로 루트에 위치
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging

from config import settings
from opensearch_client import get_opensearch_client, check_connection, create_index_if_not_exists
from routers.items import router as items_router
from routers.users import router as users_router
from models.item import get_item_index_mapping, CategoryEnum
from models.user import get_user_index_mapping, RoleEnum

# 로깅 설정 (콘솔에 정보 출력)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    애플리케이션 생명주기 관리
    
    - 시작 시: OpenSearch 연결 확인 및 인덱스 생성
    - 종료 시: 정리 작업 수행
    """
    # 시작 시 실행
    logger.info("애플리케이션 시작 중...")
    
    # OpenSearch 클라이언트 생성
    client = get_opensearch_client()
    
    # 연결 확인 (비동기 처리)
    import asyncio
    loop = asyncio.get_running_loop()
    is_connected = await loop.run_in_executor(
        None,
        lambda: check_connection(client)
    )
    
    if not is_connected:
        logger.warning("⚠️  OpenSearch 연결 실패. 서버가 실행 중인지 확인하세요.")
        logger.warning("   docker-compose가 실행 중인지 확인: docker-compose ps")
    else:
        logger.info("✅ OpenSearch 연결 성공!")
        
        # items 인덱스 생성
        item_mapping = get_item_index_mapping()
        await loop.run_in_executor(
            None,
            lambda: create_index_if_not_exists(client, "items", item_mapping)
        )
        logger.info("✅ items 인덱스 준비 완료")
        
        # users 인덱스 생성
        user_mapping = get_user_index_mapping()
        await loop.run_in_executor(
            None,
            lambda: create_index_if_not_exists(client, "users", user_mapping)
        )
        logger.info("✅ users 인덱스 준비 완료")
    
    # yield 이후는 앱이 요청을 처리하는 구간
    yield
    
    # 종료 시 실행
    logger.info("애플리케이션 종료 중...")


# FastAPI 앱 생성
app = FastAPI(
    title=settings.APP_NAME,           # API 문서 제목
    version=settings.APP_VERSION,     # 버전
    description="OpenSearch를 사용한 FastAPI CRUD 애플리케이션",
    docs_url="/docs",                  # Swagger UI 경로
    redoc_url="/redoc",                 # ReDoc 경로
    lifespan=lifespan                   # 생명주기 관리 함수
)

# CORS 설정 (다른 도메인에서 접근 허용)
# 프로덕션에서는 특정 도메인만 허용해야 합니다
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],              # 모든 도메인 허용
    allow_credentials=True,
    allow_methods=["*"],              # 모든 HTTP 메서드 허용
    allow_headers=["*"],              # 모든 헤더 허용
)

# 라우터 등록
# app.include_router()로 라우터를 연결합니다
# 이렇게 하면 각 라우터의 모든 엔드포인트가 활성화됩니다
app.include_router(items_router)
app.include_router(users_router)


# OpenAPI 스키마 커스터마이징 (Optional Enum 드롭다운 표시)
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    
    from fastapi.openapi.utils import get_openapi
    
    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    
    # category와 role Query Parameter에 enum 추가
    if "paths" in openapi_schema:
        for path, methods in openapi_schema["paths"].items():
            if "get" in methods and "parameters" in methods["get"]:
                parameters = methods["get"]["parameters"]
                for param in parameters:
                    if param.get("name") == "category" and param.get("in") == "query":
                        param["schema"] = {
                            "type": "string",
                            "enum": [e.value for e in CategoryEnum],
                            "nullable": True
                        }
                    elif param.get("name") == "role" and param.get("in") == "query":
                        param["schema"] = {
                            "type": "string",
                            "enum": [e.value for e in RoleEnum],
                            "nullable": True
                        }
    
    app.openapi_schema = openapi_schema
    return app.openapi_schema

app.openapi = custom_openapi


@app.get("/")
async def root():
    """
    루트 엔드포인트
    
    GET /
    
    서버가 정상적으로 실행 중인지 확인하는 용도입니다.
    """
    return {
        "message": "OpenSearch FastAPI CRUD API",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/health")
async def health_check():
    """
    헬스 체크 엔드포인트
    
    GET /health
    
    서버와 OpenSearch의 상태를 확인합니다.
    모니터링 시스템에서 사용할 수 있습니다.
    """
    client = get_opensearch_client()
    is_connected = check_connection(client)
    
    return {
        "status": "healthy" if is_connected else "unhealthy",
        "opensearch_connected": is_connected,
        "version": settings.APP_VERSION
    }


# 직접 실행할 때 사용 (python app.py)
if __name__ == "__main__":
    import uvicorn
    # import string 방식 사용 (reload 지원)
    # "app:app" = app.py 파일의 app 변수 (FastAPI 인스턴스)
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)

