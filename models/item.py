"""
Item 모델 정의 (item.py)

아이템 관련 Pydantic 모델과 OpenSearch 인덱스 매핑을 정의합니다.
"""

from pydantic import BaseModel, Field, ConfigDict, model_validator
from typing import Any
from datetime import datetime
from enum import Enum


# ==================== 선택 가능한 값 정의 ====================

class CategoryEnum(str, Enum):
    """
    카테고리 선택 목록
    
    Swagger UI에서 드롭다운으로 표시됩니다.
    """
    ELECTRONICS = "전자제품"
    CLOTHING = "의류"
    FOOD = "식품"
    BOOKS = "도서"
    SPORTS = "스포츠"
    BEAUTY = "뷰티"
    HOME = "홈/인테리어"
    TOYS = "장난감"
    OTHER = "기타"


# 허용되는 metadata 키 목록
ALLOWED_METADATA_KEYS = {
    "color",      # 색상
    "size",       # 사이즈
    "brand",      # 브랜드
    "ram",        # RAM (전자제품)
    "storage",    # 저장공간 (전자제품)
    "weight",     # 무게
    "material",   # 재질
    "warranty",   # 보증기간
    "origin",     # 원산지
    "model"       # 모델명
}


# ==================== Item 모델 정의 ====================

class ItemBase(BaseModel):
    """
    아이템의 기본 모델 (공통 필드)
    
    Create와 Update에서 공통으로 사용하는 필드들을 정의합니다.
    """
    title: str = Field(..., description="아이템 제목", min_length=1, max_length=200)
    description: str | None = Field(None, description="아이템 설명", max_length=1000)
    price: float = Field(..., description="가격", ge=0)
    category: CategoryEnum | None = Field(
        None, 
        description="카테고리 (선택 목록에서 선택)",
        examples=["전자제품", "의류", "식품"]
    )
    tags: list[str] | None = Field(default_factory=list, description="태그 목록")
    metadata: dict[str, Any] | None = Field(
        default_factory=dict, 
        description=f"추가 메타데이터 (허용 키: {', '.join(sorted(ALLOWED_METADATA_KEYS))})",
        examples=[{"color": "silver", "ram": "16GB"}]
    )
    
    @model_validator(mode='after')
    def validate_metadata_keys(self):
        """
        metadata의 키가 허용 목록에 있는지 검증합니다.
        """
        if self.metadata:
            invalid_keys = set(self.metadata.keys()) - ALLOWED_METADATA_KEYS
            if invalid_keys:
                raise ValueError(
                    f"허용되지 않는 metadata 키: {', '.join(invalid_keys)}. "
                    f"허용 키: {', '.join(sorted(ALLOWED_METADATA_KEYS))}"
                )
        return self


class ItemCreate(ItemBase):
    """
    아이템 생성 요청 모델
    
    POST /items/ 엔드포인트에서 사용됩니다.
    ItemBase의 모든 필드를 상속받습니다.
    """
    pass


class ItemUpdate(BaseModel):
    """
    아이템 업데이트 요청 모델 (부분 업데이트)
    
    PATCH /items/{item_id} 엔드포인트에서 사용됩니다.
    모든 필드가 Optional이므로 원하는 필드만 업데이트할 수 있습니다.
    """
    title: str | None = Field(None, description="아이템 제목", min_length=1, max_length=200)
    description: str | None = Field(None, description="아이템 설명", max_length=1000)
    price: float | None = Field(None, description="가격", ge=0)
    category: CategoryEnum | None = Field(
        None, 
        description="카테고리 (선택 목록에서 선택)",
        examples=["전자제품", "의류", "식품"]
    )
    tags: list[str] | None = Field(None, description="태그 목록")
    metadata: dict[str, Any] | None = Field(
        None, 
        description=f"추가 메타데이터 (허용 키: {', '.join(sorted(ALLOWED_METADATA_KEYS))})"
    )
    
    @model_validator(mode='after')
    def validate_metadata_keys(self):
        """
        metadata의 키가 허용 목록에 있는지 검증합니다.
        """
        if self.metadata:
            invalid_keys = set(self.metadata.keys()) - ALLOWED_METADATA_KEYS
            if invalid_keys:
                raise ValueError(
                    f"허용되지 않는 metadata 키: {', '.join(invalid_keys)}. "
                    f"허용 키: {', '.join(sorted(ALLOWED_METADATA_KEYS))}"
                )
        return self


class ItemResponse(ItemBase):
    """
    아이템 응답 모델
    
    GET 요청의 응답으로 사용됩니다.
    OpenSearch에서 가져온 문서에 ID와 타임스탬프를 추가합니다.
    """
    id: str = Field(..., description="문서 ID")
    created_at: datetime | None = Field(None, description="생성 시간")
    updated_at: datetime | None = Field(None, description="수정 시간")
    
    model_config = ConfigDict(from_attributes=True)


class ItemSearchResponse(BaseModel):
    """
    검색 결과 응답 모델
    
    GET /items/ (검색) 엔드포인트의 응답으로 사용됩니다.
    검색 결과 목록과 메타 정보를 포함합니다.
    """
    total: int = Field(..., description="전체 결과 수")
    items: list[ItemResponse] = Field(..., description="검색 결과 목록")
    took: int = Field(..., description="쿼리 실행 시간 (밀리초)")


# ==================== OpenSearch 인덱스 매핑 생성 ====================

def get_item_index_mapping() -> dict[str, Any]:
    """
    Item 모델에 대한 OpenSearch 인덱스 매핑을 생성합니다.
    
    이 함수는 ItemBase 모델을 기반으로
    OpenSearch 인덱스 매핑을 자동 생성합니다.
    
    Returns:
        dict[str, Any]: OpenSearch 인덱스 매핑 딕셔너리
    
    사용 예시:
        mapping = get_item_index_mapping()
        create_index_if_not_exists(client, "items", mapping)
    """
    return {
        "properties": {
            # ItemBase 모델의 필드들을 기반으로 매핑 정의
            "title": {"type": "text", "analyzer": "standard"},      # title: str → 텍스트 검색
            "description": {"type": "text", "analyzer": "standard"}, # description: str → 텍스트 검색
            "price": {"type": "float"},                              # price: float → 숫자 계산/정렬
            "category": {"type": "keyword"},                         # category: str → 정확히 일치 검색
            "tags": {"type": "keyword"},                             # tags: List[str] → 배열, 정확히 일치
            "metadata": {"type": "object"},                          # metadata: Dict → JSON 객체
            # 자동으로 추가되는 타임스탬프 필드
            "created_at": {"type": "date"},                         # 날짜 정렬/범위 검색
            "updated_at": {"type": "date"}                           # 날짜 정렬/범위 검색
        }
    }

