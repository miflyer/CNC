from django.urls import path

from . import views

urlpatterns = [
    path("portfolio/", views.portfolio, name="portfolio"),
    path("history/", views.history, name="history"),
    path("history/export/<str:fmt>/", views.history_export, name="history_export"),
    path("leaderboard/", views.leaderboard, name="leaderboard"),
]
