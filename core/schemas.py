"""
core/schemas.py
---------------
Pydantic v2 models for strategy request validation.
"""

from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator


class AccountConfig(BaseModel):
    equity_usd:          float = Field(..., gt=0,    description="Total account equity in USD")
    risk_per_idea_pct:   float = Field(..., gt=0, le=100, description="Max % of equity to risk per trade idea")
    max_position_pct:    float = Field(..., gt=0, le=100, description="Max % of equity for total position size")


class ThesisConfig(BaseModel):
    direction:           Literal["long", "short"]
    play_type:           str   = "breakout"
    time_horizon:        str   = "1-3 days"
    invalidation_level:  float = Field(..., gt=0)
    allow_overnight:     bool  = True


class LevelsConfig(BaseModel):
    support:    List[float] = Field(default_factory=list)
    resistance: List[float] = Field(default_factory=list)


class IndicatorConfig(BaseModel):
    rsi_period: int = Field(default=14, ge=2)
    atr_period: int = Field(default=14, ge=2)
    ma_fast:    int = Field(default=9,  ge=2)
    ma_slow:    int = Field(default=20, ge=2)


class ExecutionConfig(BaseModel):
    use_ladders:       bool  = True
    ladder_rungs:      int   = Field(default=4, ge=1, le=10)
    max_slippage_pct:  float = Field(default=0.3, ge=0)


class StrategyRequest(BaseModel):
    ticker:           str
    timeframe:        str                     = "5m"
    side:             Literal["long", "short"]
    account:          AccountConfig
    thesis:           ThesisConfig
    levels:           LevelsConfig            = Field(default_factory=LevelsConfig)
    indicator_config: IndicatorConfig         = Field(default_factory=IndicatorConfig)
    execution:        ExecutionConfig         = Field(default_factory=ExecutionConfig)

    @model_validator(mode="after")
    def side_matches_direction(self) -> "StrategyRequest":
        if self.side != self.thesis.direction:
            raise ValueError(
                f"'side' ({self.side}) must match 'thesis.direction' ({self.thesis.direction})."
            )
        return self
