"""
아이템 CRUD 라우터 (items.py)

이 파일의 역할:
1. 아이템에 대한 모든 API 엔드포인트를 정의합니다
2. Create, Read, Update, Delete 작업을 구현합니다
3. OpenSearch와 실제로 통신하여 데이터를 저장/조회합니다

각 엔드포인트의 역할:
- POST /items/ : 새 아이템 생성
- GET /items/{id} : 특정 아이템 조회
- GET /items/ : 아이템 검색 (필터링, 정렬)
- PUT /items/{id} : 아이템 전체 업데이트
- PATCH /items/{id} : 아이템 부분 업데이트
- DELETE /items/{id} : 아이템 삭제
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from opensearchpy import OpenSearch
from opensearchpy.exceptions import NotFoundError
import logging
import asyncio

from models.item import (
    ItemCreate,      # 생성 요청 모델
    ItemUpdate,      # 업데이트 요청 모델
    ItemResponse,    # 응답 모델
    ItemSearchResponse,  # 검색 응답 모델
    CategoryEnum     # 카테고리 Enum
)
from opensearch_client import get_opensearch_client

logger = logging.getLogger(__name__)

# 라우터 생성 (prefix는 모든 경로 앞에 붙습니다)
router = APIRouter(prefix="/items", tags=["items"])

# 인덱스 이름 (OpenSearch에서 사용할 인덱스)
INDEX_NAME = "items"


def get_client() -> OpenSearch:
    """
    의존성 주입 함수
    
    FastAPI의 Depends를 사용하여 각 엔드포인트에서
    OpenSearch 클라이언트를 자동으로 주입받을 수 있습니다.
    """
    return get_opensearch_client()


# ==================== CREATE (생성) ====================

@router.post("/", response_model=ItemResponse, status_code=201)
async def create_item(
    item: ItemCreate,
    client: OpenSearch = Depends(get_client)
):
    """
    새 아이템 생성 (CREATE)
    
    POST /items/
    
    요청 본문 예시:
    {
        "title": "MacBook Pro",
        "description": "애플 노트북",
        "price": 3290000.0,
        "category": "전자제품",
        "tags": ["노트북", "애플"]
    }
    
    작동 방식:
    1. 요청 데이터를 받습니다 (ItemCreate 모델로 검증됨)
    2. 생성 시간과 수정 시간을 추가합니다
    3. OpenSearch에 문서를 저장합니다 (client.index)
    4. 저장된 문서를 조회하여 반환합니다
    """
    try:
        from datetime import datetime, timezone
        
        # Pydantic 모델을 딕셔너리로 변환
        document = item.model_dump()
        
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
        return ItemResponse(
            id=doc["_id"],           # OpenSearch가 생성한 문서 ID
            **doc["_source"]         # 문서 내용
        )
        
    except Exception as e:
        logger.error(f"문서 생성 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")


# ==================== READ (조회) ====================

@router.get("/{item_id}", response_model=ItemResponse)
async def get_item(
    item_id: str,
    client: OpenSearch = Depends(get_client)
):
    """
    특정 아이템 조회 (READ)
    
    GET /items/{item_id}
    
    예시: GET /items/abc123
    
    작동 방식:
    1. URL에서 item_id를 받습니다
    2. OpenSearch에서 해당 ID의 문서를 조회합니다 (client.get)
    3. 문서가 없으면 404 에러를 반환합니다
    4. 있으면 문서를 반환합니다
    """
    try:
        # OpenSearch에서 문서 조회 (비동기 처리)
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: client.get(index=INDEX_NAME, id=item_id)
        )
        
        return ItemResponse(
            id=response["_id"],
            **response["_source"]
        )
        
    except NotFoundError:
        # 문서를 찾을 수 없으면 404 에러
        raise HTTPException(status_code=404, detail=f"아이템을 찾을 수 없습니다: {item_id}")
    except Exception as e:
        logger.error(f"문서 조회 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")


@router.get("/", response_model=ItemSearchResponse)
async def search_items(
    query: str | None = Query(None, description="검색어"),
    category: CategoryEnum | None = Query(None, description="카테고리 필터"),
    min_price: float | None = Query(None, description="최소 가격", ge=0),
    max_price: float | None = Query(None, description="최대 가격", ge=0),
    page: int = Query(1, description="페이지 번호", ge=1),
    size: int = Query(10, description="페이지 크기", ge=1, le=100),
    sort_by: str = Query("created_at", description="정렬 필드"),
    sort_order: str = Query("desc", description="정렬 순서 (asc/desc)"),
    client: OpenSearch = Depends(get_client)
):
    """
    아이템 검색 (READ - 검색)
    
    GET /items/?query=노트북&category=전자제품&min_price=1000000
    
    작동 방식:
    1. 쿼리 파라미터로 검색 조건을 받습니다
    2. OpenSearch 쿼리 DSL을 구성합니다
    3. client.search()로 검색을 실행합니다
    4. 결과를 반환합니다
    """
    try:
        # 쿼리 구성
        must_clauses = []  # 반드시 만족해야 하는 조건
        filter_clauses = []  # 필터 조건
        
        # 텍스트 검색 (제목과 설명에서 검색)
        if query:
            # 와일드카드로 부분 문자열 검색 (한글 부분 검색 지원)
            # *에드워드* 형태로 검색하면 "에드워드에릭피규어"도 찾을 수 있음
            must_clauses.append({
                "bool": {
                    "should": [
                        {
                            "wildcard": {
                                "title": {
                                    "value": f"*{query}*",
                                    "boost": 2.0  # title에 더 높은 가중치
                                }
                            }
                        },
                        {
                            "wildcard": {
                                "description": {
                                    "value": f"*{query}*"
                                }
                            }
                        }
                    ],
                    "minimum_should_match": 1
                }
            })
        
        # 카테고리 필터
        if category:
            filter_clauses.append({"term": {"category": category.value}})
        
        # 가격 범위 필터
        price_range = {}
        if min_price is not None:
            price_range["gte"] = min_price  # gte = greater than or equal
        if max_price is not None:
            price_range["lte"] = max_price  # lte = less than or equal
        if price_range:
            filter_clauses.append({"range": {"price": price_range}})
        
        # 검색 쿼리 본문 구성
        query_body = {
            "from": (page - 1) * size,  # 페이지네이션: 시작 위치
            "size": size,                # 페이지네이션: 가져올 개수
            "sort": [
                {sort_by: {"order": sort_order}}  # 정렬
            ]
        }
        
        # 쿼리 조건이 있으면 추가
        if must_clauses or filter_clauses:
            query_body["query"] = {
                "bool": {}
            }
            if must_clauses:
                query_body["query"]["bool"]["must"] = must_clauses
            if filter_clauses:
                query_body["query"]["bool"]["filter"] = filter_clauses
        else:
            # 조건이 없으면 모든 문서 조회
            query_body["query"] = {"match_all": {}}
        
        # 검색 실행 (비동기 처리)
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: client.search(index=INDEX_NAME, body=query_body)
        )
        
        # 결과 변환
        items = []
        for hit in response["hits"]["hits"]:
            items.append(
                ItemResponse(
                    id=hit["_id"],
                    **hit["_source"]
                )
            )
        
        return ItemSearchResponse(
            total=response["hits"]["total"]["value"],  # 전체 결과 수
            items=items,                               # 결과 목록
            took=response["took"]                      # 실행 시간
        )
        
    except Exception as e:
        logger.error(f"검색 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"검색 오류: {str(e)}")


# ==================== UPDATE (수정) ====================

@router.put("/{item_id}", response_model=ItemResponse)
async def update_item(
    item_id: str,
    item: ItemUpdate,
    client: OpenSearch = Depends(get_client)
):
    """
    아이템 전체 업데이트 (UPDATE)
    
    PUT /items/{item_id}
    
    작동 방식:
    1. 기존 문서를 조회합니다
    2. 새로운 데이터로 전체를 교체합니다
    3. 수정 시간을 업데이트합니다
    4. 저장합니다
    """
    try:
        from datetime import datetime, timezone
        
        # 기존 문서 조회 (비동기 처리)
        loop = asyncio.get_running_loop()
        try:
            existing = await loop.run_in_executor(
                None,
                lambda: client.get(index=INDEX_NAME, id=item_id)
            )
            existing_source = existing["_source"]
        except NotFoundError:
            raise HTTPException(status_code=404, detail=f"아이템을 찾을 수 없습니다: {item_id}")
        
        # 업데이트할 데이터 준비 (제공된 필드만)
        update_data = item.model_dump(exclude_unset=True)
        update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
        
        # 기존 데이터와 병합
        updated_source = {**existing_source, **update_data}
        
        # 문서 업데이트 (비동기 처리)
        await loop.run_in_executor(
            None,
            lambda: client.index(index=INDEX_NAME, id=item_id, body=updated_source)
        )
        
        # 업데이트된 문서 조회 (비동기 처리)
        doc = await loop.run_in_executor(
            None,
            lambda: client.get(index=INDEX_NAME, id=item_id)
        )
        
        return ItemResponse(
            id=doc["_id"],
            **doc["_source"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"문서 업데이트 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")


@router.patch("/{item_id}", response_model=ItemResponse)
async def partial_update_item(
    item_id: str,
    item: ItemUpdate,
    client: OpenSearch = Depends(get_client)
):
    """
    아이템 부분 업데이트 (UPDATE - Partial)
    
    PATCH /items/{item_id}
    
    PUT과의 차이:
    - PUT: 전체 필드를 교체 (모든 필드 필요)
    - PATCH: 제공된 필드만 업데이트 (일부 필드만 가능)
    
    작동 방식:
    1. client.update()를 사용하여 부분 업데이트
    2. 제공된 필드만 변경됩니다
    """
    try:
        from datetime import datetime, timezone
        
        # 업데이트할 필드 준비
        update_fields = item.model_dump(exclude_unset=True)
        update_fields["updated_at"] = datetime.now(timezone.utc).isoformat()
        
        # OpenSearch update API 사용 (부분 업데이트, 비동기 처리)
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: client.update(
                index=INDEX_NAME,
                id=item_id,
                body={"doc": update_fields}  # doc 안에 업데이트할 필드
            )
        )
        
        # 업데이트된 문서 조회 (비동기 처리)
        doc = await loop.run_in_executor(
            None,
            lambda: client.get(index=INDEX_NAME, id=item_id)
        )
        
        return ItemResponse(
            id=doc["_id"],
            **doc["_source"]
        )
        
    except NotFoundError:
        raise HTTPException(status_code=404, detail=f"아이템을 찾을 수 없습니다: {item_id}")
    except Exception as e:
        logger.error(f"문서 부분 업데이트 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")


# ==================== DELETE (삭제) ====================

@router.delete("/{item_id}", status_code=204)
async def delete_item(
    item_id: str,
    client: OpenSearch = Depends(get_client)
):
    """
    아이템 삭제 (DELETE)
    
    DELETE /items/{item_id}
    
    작동 방식:
    1. client.delete()로 문서를 삭제합니다
    2. 204 No Content 상태 코드를 반환합니다 (응답 본문 없음)
    """
    try:
        # OpenSearch에서 문서 삭제 (비동기 처리)
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: client.delete(index=INDEX_NAME, id=item_id)
        )
        return None  # 204는 응답 본문이 없습니다
        
    except NotFoundError:
        raise HTTPException(status_code=404, detail=f"아이템을 찾을 수 없습니다: {item_id}")
    except Exception as e:
        logger.error(f"문서 삭제 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=f"서버 오류: {str(e)}")

