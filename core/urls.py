from django.urls import path
from . import views

urlpatterns = [
    # Auth
    path("", views.index_view, name="index"),
    path("login/", views.login_view, name="login"),
    path("signup/", views.signup_view, name="signup"),
    path("logout/", views.logout_view, name="logout"),
    # Dashboards
    path("dashboard/utente/", views.dashboard_utente, name="dashboard_utente"),
    path("dashboard/operatore/", views.dashboard_operatore, name="dashboard_operatore"),
    path(
        "dashboard/amministrazione/",
        views.dashboard_amministrazione,
        name="dashboard_amministrazione",
    ),
    # API Utente
    path("api/prenota/", views.api_prenota_mezzo, name="api_prenota_mezzo"),
    path("api/sblocca/", views.api_sblocca_mezzo, name="api_sblocca_mezzo"),
    path("api/termina/", views.api_termina_corsa, name="api_termina_corsa"),
    path("api/segnala_guasto/", views.api_segnala_guasto, name="api_segnala_guasto"),
    path("api/stima_costo/", views.api_stima_costo, name="api_stima_costo"),
    path("api/dettaglio_mezzo/", views.api_dettaglio_mezzo, name="api_dettaglio_mezzo"),
    path("api/chat_assistenza/", views.api_chat_assistenza, name="api_chat_assistenza"),
    path(
        "api/gestione_pagamento/",
        views.api_gestione_pagamento,
        name="api_gestione_pagamento",
    ),
    path(
        "api/applica_promozione/",
        views.api_applica_promozione,
        name="api_applica_promozione",
    ),
    path(
        "api/calcola_percorso/", views.api_calcola_percorso, name="api_calcola_percorso"
    ),
    # API Operatore
    path(
        "api/operatore_azione/", views.api_operatore_azione, name="api_operatore_azione"
    ),
    path(
        "api/operatore_manutenzione/",
        views.api_pianifica_manutenzione,
        name="api_pianifica_manutenzione",
    ),
    path(
        "api/operatore_ticket/", views.api_operatore_ticket, name="api_operatore_ticket"
    ),
    path(
        "api/operatore_sanzione/",
        views.api_operatore_sanzione,
        name="api_operatore_sanzione",
    ),
    path(
        "api/operatore_dettaglio_corsa/",
        views.api_operatore_dettaglio_corsa,
        name="api_operatore_dettaglio_corsa",
    ),
    path(
        "api/operatore_area_parcheggio/",
        views.api_operatore_area_parcheggio,
        name="api_operatore_area_parcheggio",
    ),
    # API Amministrazione
    path("api/admin_sanzione/", views.api_admin_sanzione, name="api_admin_sanzione"),
    path("api/admin_zona/", views.api_admin_zona, name="api_admin_zona"),
    path(
        "api/admin_elimina_zona/",
        views.api_admin_elimina_zona,
        name="api_admin_elimina_zona",
    ),
    path("api/admin_report/", views.api_admin_report, name="api_admin_report"),
    path(
        "api/admin_notifica_letta/",
        views.api_notifica_infrazione_letta,
        name="api_notifica_infrazione_letta",
    ),
    path(
        "api/admin_simula_infrazioni/",
        views.api_admin_simula_infrazioni,
        name="api_admin_simula_infrazioni",
    ),
]
