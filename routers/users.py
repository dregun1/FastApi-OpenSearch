"""
사용자 CRUD 라우터 (users.py)

이 파일의 역할:
1. 사용자에 대한 모든 API 엔드포인트를 정의합니다
2. Create, Read, Update, Delete 작업을 구현합니다
3. OpenSearch와 실제로 통신하여 데이터를 저장/조회합니다

각 엔드포인트의 역할:
- POST /users/ : 새 사용자 생성
- GET /users/{id} : 특정 사용자 조회
- GET /users/ : 사용자 검색 (필터링, 정렬)
- PUT /users/{id} : 사용자 전체 업데이트
- PATCH /users/{id} : 사용자 부분 업데이트
- DELETE /users/{id} : 사용자 삭제
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from opensearchpy import OpenSearch
from opensearchpy.exceptions import NotFoundError
import logging
import asyncio

from models.user import (
    UserCreate,      # 생성 요청 모델
    UserUpdate,      # 업데이트 요청 모델
    UserResponse,    # 응답 모델
    UserSearchResponse,  # 검색 응답 모델
    RoleEnum         # 역할 Enum
)
from opensearch_client import get_opensearch_client

logger = logging.getLogger(__name__)

# 라우터 생성 (prefix는 모든 경로 앞에 붙습니다)
router = APIRouter(prefix="/users", tags=["users"])

# 인덱스 이름 (OpenSearch에서 사용할 인덱스)
INDEX_NAME = "users"


def get_client() -> OpenSearch:
    """
    의존성 주입 함수
    
    FastAPI의 Depends를 사용하여 각 엔드포인트에서
    OpenSearch 클라이언트를 자동으로 주입받을 수 있습니다.
    """
    return get_opensearch_client()


# ==================== CREATE (생성) ====================

@router.post("/", response_model=UserResponse, status_code=201)
async def create_user(
    user: UserCreate,
    client: OpenSearch = Depends(get_client)
):
    """
    새 사용자 생성 (CREATE)
    
    POST /users/
    
    요청 본문 예시:
    {
        "email": "user@example.com",
        "name": "홍길동",
        "age": 25,
        "role": "user"
    }
    """
    try:
        from datetime import datetime, timezone
        
        # Pydantic 모델을 딕셔너리로 변환
        document = user.model_dump()
        
        # 타임스탬프 추가 (UTC 시간)
        now = datetime.now(timezone.utc)
        document["created_at"] = now.isoformat()
        document["updated_at"] = now.isoformat()
        
        # OpenSearch에 문서 저장 (비동기 처리)
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: client.index(index=INDEX_NAME, body=document)
        )
        
        # 저장된 문서의 ID를 받아서 조회 (비동기 처리)
        doc = await loop.run_in_executor(
            None,
            lambda: client.get(index=INDEX_NAME, id=response["_id"])
        )
        
        # 응답 모델로 변환하여 반환
        return UserResponse(
            id=doc["_id"],
            **doc["_source"]
        )
        
    except Exception as e:
        logger.error(f"문서 생성 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")


# ==================== READ (조회) ====================

@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: str,
    client: OpenSearch = Depends(get_client)
):
    """
    특정 사용자 조회 (READ)
    
    GET /users/{user_id}
    
    예시: GET /users/abc123
    """
    try:
        # OpenSearch에서 문서 조회 (비동기 처리)
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: client.get(index=INDEX_NAME, id=user_id)
        )
        
        return UserResponse(
            id=response["_id"],
            **response["_source"]
        )
        
    except NotFoundError:
        # 문서를 찾을 수 없으면 404 에러
        raise HTTPException(status_code=404, detail=f"사용자를 찾을 수 없습니다: {user_id}")
    except Exception as e:
        logger.error(f"문서 조회 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")


@router.get("/", response_model=UserSearchResponse)
async def search_users(
    query: str | None = Query(None, description="검색어 (이름)"),
    role: RoleEnum | None = Query(None, description="역할 필터"),
    min_age: int | None = Query(None, description="최소 나이", ge=0),
    max_age: int | None = Query(None, description="최대 나이", ge=0),
    page: int = Query(1, description="페이지 번호", ge=1),
    size: int = Query(10, description="페이지 크기", ge=1, le=100),
    sort_by: str = Query("created_at", description="정렬 필드"),
    sort_order: str = Query("desc", description="정렬 순서 (asc/desc)"),
    client: OpenSearch = Depends(get_client)
):
    """
    사용자 검색 (READ - 검색)
    
    GET /users/?query=홍길동&role=user&min_age=20
    """
    try:
        from datetime import datetime, timezone
        
        # 페이지네이션 계산
        from_index = (page - 1) * size
        
        # 검색 쿼리 구성
        must_clauses = []
        filter_clauses = []
        
        # 텍스트 검색 (이름, 이메일)
        if query:
            # 와일드카드로 부분 문자열 검색 (한글 부분 검색 지원)
            # *홍길* 형태로 검색하면 "홍길동"도 찾을 수 있음
            must_clauses.append({
                "bool": {
                    "should": [
                        {
                            "wildcard": {
                                "name": {
                                    "value": f"*{query}*",
                                    "boost": 2.0  # name에 더 높은 가중치
                                }
                            }
                        },
                        {
                            "wildcard": {
                                "email": {
                                    "value": f"*{query}*"
                                }
                            }
                        }
                    ],
                    "minimum_should_match": 1
                }
            })
        
        # 필터 조건
        if role:
            filter_clauses.append({"term": {"role": role}})
        
        if min_age is not None:
            filter_clauses.append({"range": {"age": {"gte": min_age}}})
        
        if max_age is not None:
            filter_clauses.append({"range": {"age": {"lte": max_age}}})
        
        # 쿼리 본문 구성
        query_body = {
            "from": from_index,
            "size": size,
            "sort": [
                {sort_by: {"order": sort_order}}
            ]
        }
        
        if must_clauses or filter_clauses:
            query_body["query"] = {
                "bool": {}
            }
            if must_clauses:
                query_body["query"]["bool"]["must"] = must_clauses
            if filter_clauses:
                query_body["query"]["bool"]["filter"] = filter_clauses
        else:
            query_body["query"] = {"match_all": {}}
        
        # OpenSearch에서 검색 (비동기 처리)
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: client.search(index=INDEX_NAME, body=query_body)
        )
        
        # 검색 결과 변환
        hits = response["hits"]["hits"]
        users = [
            UserResponse(
                id=hit["_id"],
                **hit["_source"]
            )
            for hit in hits
        ]
        
        return UserSearchResponse(
            total=response["hits"]["total"]["value"],
            users=users,
            took=response["took"]
        )
        
    except Exception as e:
        logger.error(f"검색 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")


# ==================== UPDATE (업데이트) ====================

@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    user: UserCreate,
    client: OpenSearch = Depends(get_client)
):
    """
    사용자 전체 업데이트 (UPDATE)
    
    PUT /users/{user_id}
    
    모든 필드를 새 값으로 교체합니다.
    """
    try:
        from datetime import datetime, timezone
        
        # 기존 문서 조회
        loop = asyncio.get_running_loop()
        existing_doc = await loop.run_in_executor(
            None,
            lambda: client.get(index=INDEX_NAME, id=user_id)
        )
        
        # 새 문서 데이터 준비
        document = user.model_dump()
        document["created_at"] = existing_doc["_source"].get("created_at")
        document["updated_at"] = datetime.now(timezone.utc).isoformat()
        
        # 문서 업데이트 (비동기 처리)
        await loop.run_in_executor(
            None,
            lambda: client.index(index=INDEX_NAME, id=user_id, body=document)
        )
        
        # 업데이트된 문서 조회
        updated_doc = await loop.run_in_executor(
            None,
            lambda: client.get(index=INDEX_NAME, id=user_id)
        )
        
        return UserResponse(
            id=updated_doc["_id"],
            **updated_doc["_source"]
        )
        
    except NotFoundError:
        raise HTTPException(status_code=404, detail=f"사용자를 찾을 수 없습니다: {user_id}")
    except Exception as e:
        logger.error(f"문서 업데이트 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")


@router.patch("/{user_id}", response_model=UserResponse)
async def patch_user(
    user_id: str,
    user_update: UserUpdate,
    client: OpenSearch = Depends(get_client)
):
    """
    사용자 부분 업데이트 (PATCH)
    
    PATCH /users/{user_id}
    
    제공된 필드만 업데이트합니다.
    """
    try:
        from datetime import datetime, timezone
        
        # 기존 문서 조회
        loop = asyncio.get_running_loop()
        existing_doc = await loop.run_in_executor(
            None,
            lambda: client.get(index=INDEX_NAME, id=user_id)
        )
        
        existing_source = existing_doc["_source"]
        
        # 업데이트할 데이터만 추출 (None이 아닌 필드만)
        update_data = user_update.model_dump(exclude_unset=True)
        
        # 기존 데이터와 병합
        updated_source = {**existing_source, **update_data}
        updated_source["updated_at"] = datetime.now(timezone.utc).isoformat()
        
        # 문서 업데이트 (비동기 처리)
        await loop.run_in_executor(
            None,
            lambda: client.index(index=INDEX_NAME, id=user_id, body=updated_source)
        )
        
        # 업데이트된 문서 조회
        updated_doc = await loop.run_in_executor(
            None,
            lambda: client.get(index=INDEX_NAME, id=user_id)
        )
        
        return UserResponse(
            id=updated_doc["_id"],
            **updated_doc["_source"]
        )
        
    except NotFoundError:
        raise HTTPException(status_code=404, detail=f"사용자를 찾을 수 없습니다: {user_id}")
    except Exception as e:
        logger.error(f"문서 업데이트 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")


# ==================== DELETE (삭제) ====================

@router.delete("/{user_id}", status_code=204)
async def delete_user(
    user_id: str,
    client: OpenSearch = Depends(get_client)
):
    """
    사용자 삭제 (DELETE)
    
    DELETE /users/{user_id}
    
    예시: DELETE /users/abc123
    """
    try:
        # 문서 삭제 (비동기 처리)
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: client.delete(index=INDEX_NAME, id=user_id)
        )
        
        # 204 No Content 반환 (본문 없음)
        return None
        
    except NotFoundError:
        raise HTTPException(status_code=404, detail=f"사용자를 찾을 수 없습니다: {user_id}")
    except Exception as e:
        logger.error(f"문서 삭제 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")

