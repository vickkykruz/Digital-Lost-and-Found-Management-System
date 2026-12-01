from django.urls import path

from . import views

app_name = "items"

urlpatterns = [
    path("", views.home, name="home"),
    path("how-it-works/", views.how_it_works, name="how"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("report/<str:kind>/", views.report_item, name="report"),
    path("found/", views.found_list, name="found_list"),
    path("lost/", views.lost_list, name="lost_list"),
    path("items/<int:pk>/", views.item_detail, name="detail"),
    path("items/<int:pk>/close/", views.close_item, name="close"),
    path("items/<int:pk>/claim/", views.claim_create, name="claim"),
    path("claims/<int:pk>/", views.claim_detail, name="claim_detail"),
    path("claims/<int:pk>/code/", views.reveal_code, name="reveal_code"),
    path("manage/", views.staff_home, name="staff_home"),
    path("manage/shelf/", views.shelf, name="shelf"),
    path("manage/claims/", views.review_queue, name="review_queue"),
    path("manage/claims/<int:pk>/", views.claim_review, name="claim_review"),
    path("manage/claims/<int:pk>/collect/", views.collect, name="collect"),
    path("manage/expired/", views.expired_items, name="expired"),
    path("manage/expired/<int:pk>/", views.dispose_item, name="dispose"),
    path("manage/audit/", views.audit_log, name="audit_log"),
    path("manage/reports/", views.reports, name="reports"),
]
