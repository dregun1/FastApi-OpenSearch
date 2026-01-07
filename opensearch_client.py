"""
OpenSearch 클라이언트 관리 파일 (opensearch_client.py)

이 파일의 역할:
1. OpenSearch 서버와 연결하는 클라이언트를 생성합니다
2. 연결 상태를 확인하는 함수를 제공합니다
3. 인덱스 생성/삭제 같은 유틸리티 함수를 제공합니다

왜 필요한가?
- OpenSearch와 통신하려면 클라이언트 객체가 필요합니다
- 여러 곳에서 재사용할 수 있도록 함수로 만들어둡니다
"""

from opensearchpy import OpenSearch, RequestsHttpConnection
from opensearchpy.exceptions import NotFoundError, RequestError
from typing import Any
import logging

from config import settings

# 로깅 설정 (에러나 정보를 출력하기 위해)
logger = logging.getLogger(__name__)


def get_opensearch_client() -> OpenSearch:
    """
    OpenSearch 클라이언트 인스턴스를 생성하고 반환합니다.
    
    이 함수를 호출하면 OpenSearch 서버와 통신할 수 있는 클라이언트를 받을 수 있습니다.
    
    Returns:
        OpenSearch: OpenSearch 클라이언트 객체
    """
    # 연결할 서버 정보 (호스트와 포트)
    hosts = [{'host': settings.OPENSEARCH_HOST, 'port': settings.OPENSEARCH_PORT}]
    
    # 인증 정보 설정 (사용자명과 비밀번호)
    http_auth = None
    if settings.OPENSEARCH_USER and settings.OPENSEARCH_PASSWORD:
        http_auth = (settings.OPENSEARCH_USER, settings.OPENSEARCH_PASSWORD)
    
    # OpenSearch 클라이언트 생성
    client = OpenSearch(
        hosts=hosts,                    # 서버 주소
        http_auth=http_auth,           # 인증 정보
        use_ssl=settings.OPENSEARCH_USE_SSL,  # SSL 사용 여부
        verify_certs=settings.OPENSEARCH_VERIFY_CERTS,  # 인증서 검증
        connection_class=RequestsHttpConnection,  # HTTP 연결 방식
        timeout=30  # 타임아웃 30초
    )
    
    return client


def check_connection(client: OpenSearch) -> bool:
    """
    OpenSearch 서버와의 연결 상태를 확인합니다.
    
    Args:
        client: OpenSearch 클라이언트 객체
        
    Returns:
        bool: 연결 성공하면 True, 실패하면 False
    """
    try:
        # client.info()는 서버 정보를 가져옵니다
        # 성공하면 연결이 정상이라는 뜻입니다
        info = client.info()
        logger.info(f"OpenSearch 연결 성공: 버전 {info['version']['number']}")
        return True
    except Exception as e:
        logger.error(f"OpenSearch 연결 실패: {str(e)}")
        return False


def create_index_if_not_exists(client: OpenSearch, index_name: str, mapping: dict[str, Any] | None = None) -> bool:
    """
    인덱스가 존재하지 않으면 생성합니다.
    
    인덱스는 데이터베이스의 테이블과 비슷한 개념입니다.
    데이터를 저장하기 전에 인덱스가 있어야 합니다.
    
    Args:
        client: OpenSearch 클라이언트
        index_name: 생성할 인덱스 이름
        mapping: 인덱스의 필드 구조 정의 (선택사항)
        
    Returns:
        bool: 성공하면 True
    """
    try:
        # 인덱스가 이미 존재하는지 확인
        if not client.indices.exists(index=index_name):
            # 인덱스가 없으면 생성
            body = {}
            if mapping:
                body["mappings"] = mapping  # 필드 구조 정의
            
            client.indices.create(index=index_name, body=body)
            logger.info(f"인덱스 생성 성공: {index_name}")
            return True
        else:
            logger.info(f"인덱스 이미 존재: {index_name}")
            return True
    except Exception as e:
        logger.error(f"인덱스 생성 실패: {str(e)}")
        return False

