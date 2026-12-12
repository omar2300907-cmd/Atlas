from django.contrib import admin
from apps.platform_core.models import (
    UserProfile, AuthToken, FamilyWalletMember, WalletExpenseLog,
    CommunityPriceReport, TeachingChallenge, StudentSimulationSubmission,
    TrackRecordEntry, UserFeedback, NewsSourceConfig, AdminAgentProposal,
    AgentCycleRun, BugReport, FeatureFlag, AutonomousRelease,
    RAGKnowledgeDocument, ForecastPredictionLog, ResearchExperiment,
    AgentLearningMemory, SubscriptionPlan, UserSubscription,
)

for _m in (
    UserProfile, AuthToken, FamilyWalletMember, WalletExpenseLog,
    CommunityPriceReport, TeachingChallenge, StudentSimulationSubmission,
    TrackRecordEntry, UserFeedback, NewsSourceConfig, AdminAgentProposal,
    AgentCycleRun, BugReport, FeatureFlag, AutonomousRelease,
    RAGKnowledgeDocument, ForecastPredictionLog, ResearchExperiment,
    AgentLearningMemory, SubscriptionPlan, UserSubscription,
):
    admin.site.register(_m)
