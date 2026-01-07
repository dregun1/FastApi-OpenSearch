"""
User 모델 정의 (user.py)

사용자 관련 Pydantic 모델과 OpenSearch 인덱스 매핑을 정의합니다.
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import Any
from datetime import datetime
from enum import Enum


# ==================== Enum 정의 ====================

class RoleEnum(str, Enum):
    """
    사용자 역할 Enum
    
    str을 상속받아서 API 문서에서 문자열로 표시됩니다.
    """
    ADMIN = "admin"           # 관리자
    USER = "user"             # 일반 사용자
    MODERATOR = "moderator"   # 중재자
    GUEST = "guest"           # 게스트


# ==================== User 모델 정의 ====================

class UserBase(BaseModel):
    """
    사용자의 기본 모델 (공통 필드)
    """
    email: str = Field(..., description="이메일 주소", min_length=1, max_length=255)
    name: str = Field(..., description="이름", min_length=1, max_length=100)
    age: int | None = Field(None, description="나이", ge=0, le=150)
    role: RoleEnum | None = Field(
        None,
        description="역할 (선택 목록에서 선택)",
        examples=["admin", "user", "moderator", "guest"]
    )
    
    model_config = ConfigDict(from_attributes=True)


class UserCreate(UserBase):
    """
    사용자 생성 요청 모델
    
    POST /users/ 엔드포인트에서 사용됩니다.
    """
    pass


class UserUpdate(BaseModel):
    """
    사용자 업데이트 요청 모델 (부분 업데이트)
    
    PATCH /users/{user_id} 엔드포인트에서 사용됩니다.
    """
    email: str | None = Field(None, description="이메일 주소", min_length=1, max_length=255)
    name: str | None = Field(None, description="이름", min_length=1, max_length=100)
    age: int | None = Field(None, description="나이", ge=0, le=150)
    role: RoleEnum | None = Field(None, description="역할 (선택 목록에서 선택)")
    
    model_config = ConfigDict(from_attributes=True)


class UserResponse(UserBase):
    """
    사용자 응답 모델
    
    GET 요청의 응답으로 사용됩니다.
    """
    id: str = Field(..., description="사용자 ID")
    created_at: datetime | None = Field(None, description="생성 시간")
    updated_at: datetime | None = Field(None, description="수정 시간")
    
    model_config = ConfigDict(from_attributes=True)


class UserSearchResponse(BaseModel):
    """
    사용자 검색 결과 응답 모델
    
    GET /users/ (검색) 엔드포인트의 응답으로 사용됩니다.
    """
    total: int = Field(..., description="전체 결과 수")
    users: list[UserResponse] = Field(..., description="검색 결과 목록")
    took: int = Field(..., description="쿼리 실행 시간 (밀리초)")


# ==================== User 인덱스 매핑 생성 ====================

def get_user_index_mapping() -> dict[str, Any]:
    """
    User 모델에 대한 OpenSearch 인덱스 매핑을 생성합니다.
    
    Returns:
        dict[str, Any]: OpenSearch 인덱스 매핑 딕셔너리
    
    사용 예시:
        mapping = get_user_index_mapping()
        create_index_if_not_exists(client, "users", mapping)
    """
    return {
        "properties": {
            # UserBase 모델의 필드들을 기반으로 매핑 정의
            "email": {"type": "keyword"},                            # email: str → 정확히 일치 검색
            "name": {"type": "text", "analyzer": "standard"},       # name: str → 텍스트 검색
            "age": {"type": "integer"},                             # age: int → 숫자 계산/정렬
            "role": {"type": "keyword"},                            # role: str → 정확히 일치 검색
            # 자동으로 추가되는 타임스탬프 필드
            "created_at": {"type": "date"},                         # 날짜 정렬/범위 검색
            "updated_at": {"type": "date"}                           # 날짜 정렬/범위 검색
        }
    }

