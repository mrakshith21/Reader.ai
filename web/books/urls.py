from django.urls import path
from . import views

app_name = 'books'

urlpatterns = [
    path('', views.book_list, name='list'),
    path('<int:pk>/', views.book_detail, name='detail'),
    path('<int:pk>/delete/', views.book_delete, name='delete'),
    path('<int:pk>/messages/', views.messages_api, name='messages_api'),
    path('<int:pk>/messages/post/', views.post_message_api, name='post_message_api'),
    path('<int:pk>/chat/answer/', views.chat_answer, name='chat_answer'),
]
