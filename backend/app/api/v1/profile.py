"""学习档案与首次引导接口。"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import LearningGoal, User, UserProfile
from app.schemas.goal import GoalOut
from app.schemas.profile import (
    OnboardingRequest,
    OnboardingResponse,
    ProfileOut,
    ProfileUpdate,
)
from app.services.goal_service import archive_active_goals

router = APIRouter(prefix="/profile", tags=["学习档案"])


def get_or_create_profile(db: Session, user: User) -> UserProfile:
    profile = db.get(UserProfile, user.id)
    if profile is None:
        profile = UserProfile(user_id=user.id, display_name=user.username)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


@router.get("", response_model=ProfileOut, summary="获取学习档案")
def read_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    profile = get_or_create_profile(db, current_user)
    return ProfileOut.model_validate(profile)


@router.put("", response_model=ProfileOut, summary="更新学习档案")
def update_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    profile = get_or_create_profile(db, current_user)
    data = payload.model_dump(exclude_unset=True)

    if "display_name" in data:
        profile.display_name = (data["display_name"] or "").strip() or current_user.username
    for field in ("avatar", "level", "interests", "weekly_hours", "learning_style", "answer_mode"):
        if field in data and data[field] is not None:
            setattr(profile, field, data[field])

    db.commit()
    db.refresh(profile)
    return ProfileOut.model_validate(profile)


@router.post(
    "/onboarding",
    response_model=OnboardingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="完成首次使用引导并创建首个学习目标",
)
def complete_onboarding(
    payload: OnboardingRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OnboardingResponse:
    profile = get_or_create_profile(db, current_user)

    profile.display_name = payload.display_name.strip() or current_user.username
    profile.level = payload.level
    profile.interests = payload.interests
    profile.weekly_hours = payload.weekly_hours
    profile.learning_style = payload.learning_style
    profile.answer_mode = payload.answer_mode
    profile.onboarding_completed = True

    archive_active_goals(db, current_user.id)
    goal = LearningGoal(
        user_id=current_user.id,
        title=payload.goal_title.strip(),
        description=payload.goal_description.strip(),
        target_date=payload.target_date,
        status="active",
    )
    db.add(goal)
    db.commit()
    db.refresh(profile)
    db.refresh(goal)

    return OnboardingResponse(
        profile=ProfileOut.model_validate(profile),
        goal=GoalOut.model_validate(goal),
    )
