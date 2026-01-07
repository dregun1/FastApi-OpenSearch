"""
설정 관리 파일 (config.py)

"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    애플리케이션 설정 클래스
    
    BaseSettings를 상속받아 자동으로 .env 파일을 읽습니다.
    """
    
    # OpenSearch 연결 설정
    OPENSEARCH_HOST: str = "localhost"  # 기본값: localhost
    OPENSEARCH_PORT: int = 9200          # 기본값: 9200
    OPENSEARCH_USER: str | None = None  # 사용자명 (기본값: 없음)
    OPENSEARCH_PASSWORD: str | None = None  # 비밀번호 (기본값: 없음)
    OPENSEARCH_USE_SSL: bool = False      # SSL 사용 여부
    OPENSEARCH_VERIFY_CERTS: bool = False  # 인증서 검증 여부
    
    # 애플리케이션 설정
    APP_NAME: str = "OpenSearch FastAPI CRUD"
    APP_VERSION: str = "1.0.0"
    
    # Pydantic v2 방식: model_config 사용
    model_config = {
        "env_file": ".env",  # .env 파일에서 설정 읽기
        "case_sensitive": True  # 대소문자 구분
    }


# 전역 설정 인스턴스 생성
# 다른 파일에서 `from config import settings`로 사용
settings = Settings()

