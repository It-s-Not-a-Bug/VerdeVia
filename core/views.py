from django.shortcuts import render, redirect
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import json
from decimal import Decimal
from django.utils import timezone
from .controllers import (
    GestAutenticazione,
    GestCorsa,
    GestSegnalazione,
    GestPagamento,
    GestFlotta,
)
from .models import (
    Mezzo,
    TicketAssistenza,
    MessaggioTicket,
    SegnalazioneGuasto,
    InfrazioneZona,
    Utente,
    Corsa,
    Prenotazione,
    ZonaUrbana,
    MetodoPagamento,
    CampagnaPromozionale,
    CodicePromozionale,
    UtilizzoPromozione,
    Wallet,
)

# ==========================================
# GESTIONE AUTENTICAZIONE E SESSIONI
# ==========================================


def get_current_user(request):
    user_id = request.session.get("user_id")
    if user_id:
        try:
            return Utente.objects.get(id_utente=user_id)
        except Utente.DoesNotExist:
            pass
    return None


def require_login(view_func):
    def wrapper(request, *args, **kwargs):
        if not get_current_user(request):
            return redirect("login")
        return view_func(request, *args, **kwargs)

    return wrapper


def index_view(request):
    return redirect("login")


def login_view(request):
    if request.method == "POST":
        email = request.POST.get("email", "")
        password = request.POST.get("password", "")
        utente = GestAutenticazione.login(email, password)
        if utente:
            if utente.stato_account == Utente.StatoAccount.ATTIVO:
                request.session["user_id"] = utente.id_utente
                if utente.ruolo == Utente.Ruolo.AMMINISTRAZIONE:
                    return redirect("dashboard_amministrazione")
                elif utente.ruolo == Utente.Ruolo.OPERATORE:
                    return redirect("dashboard_operatore")
                else:
                    return redirect("dashboard_utente")
            else:
                # Account sospeso o bloccato (Notifica UC-13)
                from .models import LogDisciplinare

                ultimo_log = (
                    LogDisciplinare.objects.filter(id_utente=utente)
                    .order_by("-timestamp_azione")
                    .first()
                )
                if ultimo_log:
                    durata_str = (
                        f" per {ultimo_log.durata_giorni} giorni"
                        if ultimo_log.durata_giorni
                        else " definitivamente"
                    )
                    messaggio = f"Account {utente.get_stato_account_display().upper()}{durata_str}. Motivazione: {ultimo_log.motivazione}"
                else:
                    messaggio = (
                        f"Il tuo account è {utente.get_stato_account_display()}."
                    )
                messages.error(request, messaggio)
        else:
            messages.error(request, "Credenziali non valide.")

    return render(request, "core/login.html")


def signup_view(request):
    if request.method == "POST":
        email = request.POST.get("email")
        nome = request.POST.get("nome")
        cognome = request.POST.get("cognome")
        password = request.POST.get("password")
        data_nascita = request.POST.get("data_nascita")

        try:
            Utente.objects.create(
                nome=nome,
                cognome=cognome,
                email=email,
                password_hash=password,
                ruolo=Utente.Ruolo.UTENTE,
                stato_account=Utente.StatoAccount.ATTIVO,
                data_nascita=data_nascita,
            )
            messages.success(request, "Registrazione completata! Ora puoi accedere.")
            return redirect("login")
        except Exception:
            messages.error(
                request, "Errore durante la registrazione. Email forse già in uso."
            )

    return render(request, "core/signup.html")


def logout_view(request):
    request.session.flush()
    return redirect("login")


# ==========================================
# DASHBOARD UTENTE
# ==========================================


@require_login
def dashboard_utente(request):
    utente = get_current_user(request)
    if utente.ruolo != Utente.Ruolo.UTENTE:
        return redirect("login")

    # Controlliamo se c'è una corsa attiva
    corsa_attiva = Corsa.objects.filter(
        id_utente=utente, stato_corsa="in_corso"
    ).first()

    # Controlliamo se c'è una prenotazione attiva
    prenotazione_attiva = (
        Prenotazione.objects.filter(id_utente=utente, stato="attiva").first()
        if not corsa_attiva
        else None
    )

    # Se non c'è una corsa attiva e non c'è una prenotazione attiva, mostra i mezzi disponibili
    mezzi = (
        Mezzo.objects.filter(stato_mezzo="disponibile")
        if not corsa_attiva and not prenotazione_attiva
        else []
    )

    # Prepara dati mezzi con coordinate per calcolo distanza JS
    mezzi_data = []
    for m in mezzi:
        mezzi_data.append(
            {
                "id_mezzo": m.id_mezzo,
                "tipologia": m.tipologia,
                "tipologia_display": m.get_tipologia_display(),
                "livello_carica": m.livello_carica,
                "autonomia_stimata": float(m.autonomia_stimata),
                "livello_usura": m.livello_usura,
                "latitudine": float(m.latitudine),
                "longitudine": float(m.longitudine),
            }
        )

    # Promozioni attive dell'utente
    promozioni = CampagnaPromozionale.objects.filter(data_scadenza__gte=timezone.now())

    # Metodi di pagamento
    metodi_pagamento = MetodoPagamento.objects.filter(id_utente=utente)

    # Wallet
    wallet = Wallet.objects.filter(id_utente=utente).first()

    # UC-22: Ticket di Assistenza dell'utente
    tickets_utente = TicketAssistenza.objects.filter(id_utente=utente).order_by(
        "-id_ticket"
    )

    context = {
        "utente": utente,
        "mezzi": mezzi,
        "mezzi_data_json": json.dumps(mezzi_data),
        "corsa_attiva": corsa_attiva,
        "prenotazione_attiva": prenotazione_attiva,
        "promozioni": promozioni,
        "metodi_pagamento": metodi_pagamento,
        "wallet": wallet,
        "tickets_utente": tickets_utente,
    }
    return render(request, "core/dashboard_utente.html", context)


# ==========================================
# API UTENTE
# ==========================================


@csrf_exempt
def api_prenota_mezzo(request):
    utente = get_current_user(request)
    if not utente or request.method != "POST":
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_mezzo = data.get("id_mezzo")

    try:
        mezzo = Mezzo.objects.get(id_mezzo=id_mezzo)
        # UC-03 Passo 2, 3 e Flusso 3a: delegato al Controller GestCorsa
        prenotato = GestCorsa.prenotaMezzo(mezzo, utente)

        if prenotato:
            return JsonResponse({"success": True})
        else:
            # Flusso 3a: Mezzo non più disponibile
            return JsonResponse(
                {"success": False, "error": "Mezzo non più disponibile"}
            )
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_sblocca_mezzo(request):
    utente = get_current_user(request)
    if not utente or request.method != "POST":
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_mezzo = data.get("id_mezzo")

    try:
        mezzo = Mezzo.objects.get(id_mezzo=id_mezzo)

        # UC-04 Passo 2: Verifica corrispondenza identificativo con prenotazione attiva
        prenotazione = Prenotazione.objects.filter(
            id_utente=utente, stato="attiva"
        ).first()
        if not prenotazione or prenotazione.id_mezzo.id_mezzo != mezzo.id_mezzo:
            # Flusso 2a: Identificativo non valido o errato
            return JsonResponse(
                {
                    "success": False,
                    "error": "L'identificativo fornito non corrisponde alla tua prenotazione attiva.",
                }
            )

        res = GestCorsa.sbloccaMezzo(mezzo.id_mezzo, "1234")
        if res:
            # Segniamo la prenotazione come utilizzata
            prenotazione.stato = Prenotazione.StatoPrenotazione.UTILIZZATA
            prenotazione.save()

            # Creiamo la corsa
            # Recupera la tariffa per il tipo di mezzo
            tariffe = {
                "monopattino": Decimal("0.15"),
                "bicicletta_elettrica": Decimal("0.12"),
                "scooter": Decimal("0.25"),
            }
            tariffa = tariffe.get(mezzo.tipologia, Decimal("0.20"))

            Corsa.objects.create(
                id_utente=utente,
                id_mezzo=mezzo,
                tariffa_applicata=tariffa,
                inizio_corsa=timezone.now(),
                stato_corsa="in_corso",
            )
        return JsonResponse({"success": res})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_termina_corsa(request):
    utente = get_current_user(request)
    if not utente or request.method != "POST":
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_corsa = data.get("id_corsa")
    lat = data.get("lat", 41.1171)
    lon = data.get("lon", 16.8719)

    try:
        corsa = Corsa.objects.get(id_corsa=id_corsa)
        risultato = GestCorsa.terminaCorsa(corsa, {"lat": lat, "lon": lon})

        if not risultato.get("success", False):
            return JsonResponse(
                {
                    "success": False,
                    "error": risultato.get("errore", "Errore sconosciuto"),
                }
            )

        return JsonResponse({"success": True, "riepilogo": risultato})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_segnala_guasto(request):
    utente = get_current_user(request)
    if not utente or request.method != "POST":
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_mezzo = data.get("id_mezzo")
    problema = data.get("problema")

    try:
        mezzo = Mezzo.objects.get(id_mezzo=int(id_mezzo))
        esito = GestSegnalazione.registraSegnalazione(mezzo, utente, problema)
        if not esito.get("success"):
            return JsonResponse(
                {"success": False, "error": esito.get("errore", "Errore sconosciuto")}
            )

        return JsonResponse(esito)
    except Mezzo.DoesNotExist:
        return JsonResponse({"success": False, "error": "Mezzo non trovato"})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_chat_assistenza(request):
    """UC-22: Creazione ticket e invio messaggi chat"""
    utente = get_current_user(request)
    if not utente:
        return JsonResponse({"success": False})

    if request.method == "GET":
        id_ticket = request.GET.get("id_ticket")
        if not id_ticket:
            return JsonResponse({"success": False, "error": "id_ticket mancante"})

        try:
            ticket = TicketAssistenza.objects.get(id_ticket=id_ticket)
            # Verifica permessi
            if utente.ruolo == Utente.Ruolo.UTENTE and ticket.id_utente != utente:
                return JsonResponse({"success": False, "error": "Non autorizzato"})
            if (
                utente.ruolo == Utente.Ruolo.OPERATORE
                and ticket.id_operatore != utente
                and ticket.id_operatore is not None
            ):
                return JsonResponse(
                    {"success": False, "error": "Ticket gestito da un altro operatore"}
                )

            messaggi = MessaggioTicket.objects.filter(id_ticket=ticket).order_by(
                "timestamp"
            )

            msgs_data = []
            for m in messaggi:
                msgs_data.append(
                    {
                        "id": m.id_messaggio,
                        "mittente": m.mittente,
                        "testo": m.testo,
                        "timestamp": (
                            m.timestamp.strftime("%H:%M") if m.timestamp else ""
                        ),
                    }
                )
            return JsonResponse(
                {"success": True, "messaggi": msgs_data, "stato": ticket.stato}
            )
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)})

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            azione = data.get("azione")

            if azione == "nuovo_ticket":
                categoria = data.get("categoria", "altro")
                messaggio = data.get("messaggio", "")

                ticket = TicketAssistenza.objects.create(
                    id_utente=utente,
                    stato=TicketAssistenza.StatoTicket.APERTO,
                    categoria=categoria,
                )

                MessaggioTicket.objects.create(
                    id_ticket=ticket,
                    mittente=MessaggioTicket.Mittente.UTENTE,
                    testo=messaggio,
                    timestamp=timezone.now(),
                )
                return JsonResponse({"success": True, "id_ticket": ticket.id_ticket})

            elif azione == "invia_messaggio":
                id_ticket = data.get("id_ticket")
                testo = data.get("testo", "")

                ticket = TicketAssistenza.objects.get(id_ticket=id_ticket)
                if ticket.stato == TicketAssistenza.StatoTicket.CHIUSO:
                    return JsonResponse(
                        {
                            "success": False,
                            "error": "Ticket chiuso, impossibile inviare messaggi.",
                        }
                    )

                mittente = (
                    MessaggioTicket.Mittente.UTENTE
                    if utente.ruolo == Utente.Ruolo.UTENTE
                    else MessaggioTicket.Mittente.OPERATORE
                )

                MessaggioTicket.objects.create(
                    id_ticket=ticket,
                    mittente=mittente,
                    testo=testo,
                    timestamp=timezone.now(),
                )
                return JsonResponse({"success": True})
            else:
                return JsonResponse(
                    {"success": False, "error": "Azione non supportata."}
                )
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)})

    return JsonResponse({"success": False, "error": "Metodo non consentito."})


@csrf_exempt
def api_stima_costo(request):
    """UC-05: StimareCostoPreCorsa — include promozioni associate all'utente"""
    utente = get_current_user(request)
    if not utente or request.method != "POST":
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_mezzo = data.get("id_mezzo")
    destinazione = data.get("destinazione", {})

    try:
        stima = GestCorsa.stimaCosto(int(id_mezzo), destinazione, utente)
        return JsonResponse({"success": True, "stima": stima})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_dettaglio_mezzo(request):
    """UC-02: ConsultareCaratteristicheMezzo"""
    if request.method != "GET":
        return JsonResponse({"success": False})

    id_mezzo = request.GET.get("id_mezzo")
    try:
        mezzo = Mezzo.objects.get(id_mezzo=int(id_mezzo))

        # Flusso Alternativo 2a: Dati parzialmente non disponibili
        campi_mancanti = []
        if mezzo.livello_carica is None:
            campi_mancanti.append("Batteria")
        if mezzo.livello_usura is None:
            campi_mancanti.append("Livello usura")

        dati_parziali = len(campi_mancanti) > 0

        return JsonResponse(
            {
                "success": True,
                "dati_parziali": dati_parziali,
                "campi_mancanti": campi_mancanti,
                "mezzo": {
                    "id_mezzo": mezzo.id_mezzo,
                    "tipologia": mezzo.get_tipologia_display(),
                    "livello_carica": mezzo.livello_carica,
                    "autonomia_stimata": (
                        float(mezzo.autonomia_stimata)
                        if mezzo.autonomia_stimata is not None
                        else None
                    ),
                    "livello_usura": mezzo.livello_usura,
                    "stato": mezzo.get_stato_mezzo_display(),
                    "latitudine": float(mezzo.latitudine),
                    "longitudine": float(mezzo.longitudine),
                },
            }
        )
    except Mezzo.DoesNotExist:
        return JsonResponse({"success": False, "error": "Mezzo non trovato"})


@csrf_exempt
def api_gestione_pagamento(request):
    """UC-08/09: Gestione metodi di pagamento"""
    utente = get_current_user(request)
    if not utente or request.method != "POST":
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    azione = data.get("azione")  # 'aggiungi', 'rimuovi', 'predefinito'

    try:
        if azione == "aggiungi":
            tipo = data.get("tipo")
            riferimento = data.get("riferimento", "****")
            MetodoPagamento.objects.create(
                id_utente=utente,
                tipo=tipo,
                riferimento_cifrato=riferimento,
                is_predefinito=False,
            )
            return JsonResponse({"success": True})
        elif azione == "rimuovi":
            id_pagamento = data.get("id_pagamento")
            mp = MetodoPagamento.objects.get(
                id_pagamento=int(id_pagamento), id_utente=utente
            )
            esito = GestPagamento.rimuoviMetodoPagamento(utente, mp)
            if not esito.get("success"):
                return JsonResponse({"success": False, "error": esito.get("errore")})
            return JsonResponse({"success": True})
        elif azione == "predefinito":
            id_pagamento = data.get("id_pagamento")
            esito = GestPagamento.impostaMetodoPredefinito(
                utente.id_utente, int(id_pagamento)
            )
            if not esito.get("success"):
                return JsonResponse({"success": False, "error": esito.get("errore")})
            return JsonResponse({"success": True})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


# ==========================================
# DASHBOARD OPERATORE
# ==========================================


@require_login
def dashboard_operatore(request):
    utente = get_current_user(request)
    if utente.ruolo != Utente.Ruolo.OPERATORE:
        return redirect("login")

    # Corse terminate di recente con posizione di rilascio
    corse_terminate = Corsa.objects.filter(stato_corsa="terminata").order_by(
        "-fine_corsa"
    )[:10]

    # Utenti registrati (per gestione disciplinare)
    utenti_lista = Utente.objects.filter(ruolo="utente")

    # Aree di parcheggio configurate (UC-21, IF-OP.02, IF-OP.04)
    aree_parcheggio = ZonaUrbana.objects.filter(
        tipo_restrizione="area_parcheggio", is_attiva=True
    ).order_by("-id_zona")

    from .models import InterventoManutenzione

    context = {
        "operatore": utente,
        "flotta_totale": Mezzo.objects.count(),
        "mezzi_in_uso": Mezzo.objects.filter(stato_mezzo="in_uso").count(),
        "ticket_aperti": TicketAssistenza.objects.filter(stato="aperto").count(),
        "segnalazioni": SegnalazioneGuasto.objects.filter(
            stato_segnalazione="aperta"
        ).count(),
        "mezzi_da_revisionare": Mezzo.objects.filter(stato_mezzo="da_revisionare"),
        "mezzi_bloccati": Mezzo.objects.filter(stato_mezzo="bloccato"),
        "interventi_manutenzione": InterventoManutenzione.objects.filter(
            stato="pianificato"
        ).select_related("id_mezzo"),
        "tickets": TicketAssistenza.objects.filter(stato="aperto"),
        "my_tickets": TicketAssistenza.objects.filter(
            id_operatore=utente, stato="in_lavorazione"
        ),
        "corse_terminate": corse_terminate,
        "utenti_lista": utenti_lista,
        "aree_parcheggio": aree_parcheggio,
    }
    return render(request, "core/dashboard_operatore.html", context)


@csrf_exempt
def api_operatore_azione(request):
    """Gestisce Ispeziona, Blocca, Sblocca e Completa Manutenzione"""
    operatore = get_current_user(request)
    if (
        not operatore
        or operatore.ruolo != Utente.Ruolo.OPERATORE
        or request.method != "POST"
    ):
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    azione = data.get("azione")

    try:
        if azione == "completa_manutenzione":
            id_intervento = data.get("id_intervento")
            GestFlotta.completaManutenzione(id_intervento)
            return JsonResponse({"success": True})

        id_mezzo = data.get("id_mezzo")
        mezzo = Mezzo.objects.get(id_mezzo=id_mezzo)
        if azione == "ispeziona":
            # Risolvi le segnalazioni aperte per questo mezzo
            segnalazioni = SegnalazioneGuasto.objects.filter(
                id_mezzo=mezzo, stato_segnalazione="aperta"
            )
            for seg in segnalazioni:
                GestSegnalazione.risolviGuasto(
                    seg.id_segnalazione, operatore, "Ispezionato e risolto"
                )
            mezzo.stato_mezzo = Mezzo.StatoMezzo.DISPONIBILE
            mezzo.save()
        elif azione == "blocca":
            GestFlotta.bloccaMezzoRemoto(mezzo.id_mezzo)
        elif azione == "sblocca":
            GestFlotta.sbloccaMezzoRemoto(mezzo.id_mezzo)

        return JsonResponse({"success": True})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_pianifica_manutenzione(request):
    """API per UC-12: Pianificare Interventi Manutenzione"""
    operatore = get_current_user(request)
    if (
        not operatore
        or operatore.ruolo != Utente.Ruolo.OPERATORE
        or request.method != "POST"
    ):
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_mezzo = data.get("id_mezzo")
    descrizione = data.get("descrizione")
    data_pianificata = data.get("data_pianificata")

    if not all([id_mezzo, descrizione, data_pianificata]):
        return JsonResponse({"success": False, "error": "Dati mancanti"})

    try:
        esito = GestFlotta.pianificaManutenzione(
            id_mezzo, operatore.id_utente, descrizione, data_pianificata
        )
        if not esito:
            return JsonResponse(
                {
                    "success": False,
                    "error": "Impossibile pianificare la manutenzione (controller error)",
                }
            )
        return JsonResponse({"success": True})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_operatore_ticket(request):
    operatore = get_current_user(request)
    if (
        not operatore
        or operatore.ruolo != Utente.Ruolo.OPERATORE
        or request.method != "POST"
    ):
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_ticket = data.get("id_ticket")
    azione = data.get("azione", "prendi_in_carico")

    try:
        ticket = TicketAssistenza.objects.get(id_ticket=id_ticket)
        if azione == "prendi_in_carico":
            ticket.id_operatore = operatore
            ticket.stato = "in_lavorazione"
            ticket.save()
        elif azione == "chiudi":
            if ticket.id_operatore != operatore:
                return JsonResponse({"success": False, "error": "Non autorizzato"})
            ticket.stato = "chiuso"
            ticket.save()
        return JsonResponse({"success": True})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_operatore_sanzione(request):
    """Gestione disciplinare account utente dall'operatore (UC-13)"""
    operatore = get_current_user(request)
    if (
        not operatore
        or operatore.ruolo != Utente.Ruolo.OPERATORE
        or request.method != "POST"
    ):
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_utente = data.get("id_utente")
    azione = data.get("azione")
    motivazione = data.get("motivazione", "Provvedimento disciplinare")
    durata = data.get("durata", 3)

    try:
        utente_target = Utente.objects.get(id_utente=int(id_utente))
        if azione == "sospendi":
            GestAutenticazione.applicaRestrizione(
                utente_target, int(durata), motivazione, operatore
            )
        elif azione == "blocca":
            GestAutenticazione.applicaRestrizione(
                utente_target, None, motivazione, operatore
            )
        return JsonResponse({"success": True})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_operatore_dettaglio_corsa(request):
    """UC-23: Consultazione posizione fine corsa"""
    operatore = get_current_user(request)
    if not operatore or operatore.ruolo != Utente.Ruolo.OPERATORE:
        return JsonResponse({"success": False})

    id_corsa = request.GET.get("id_corsa")
    try:
        dettaglio = GestCorsa.dettaglioCorsa(int(id_corsa))
        if not dettaglio:
            return JsonResponse({"success": False, "error": "Corsa non trovata"})
        return JsonResponse({"success": True, "dettaglio": dettaglio})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


# ==========================================
# DASHBOARD AMMINISTRAZIONE
# ==========================================


@require_login
def dashboard_amministrazione(request):
    utente = get_current_user(request)
    if utente.ruolo != Utente.Ruolo.AMMINISTRAZIONE:
        return redirect("login")

    # IF-AP.05: Notifiche infrazioni non ancora lette
    infrazioni_non_lette = InfrazioneZona.objects.filter(notificata=False).count()

    context = {
        "infrazioni_oggi": InfrazioneZona.objects.count(),
        "utenti_sospesi": Utente.objects.filter(stato_account="sospeso").count(),
        "zone_attive": ZonaUrbana.objects.filter(is_attiva=True).count(),
        "infrazioni_non_lette": infrazioni_non_lette,
        "infrazioni_recenti": InfrazioneZona.objects.all().order_by("-id_infrazione")[
            :10
        ],
        "zone_configurate": ZonaUrbana.objects.all().order_by("-id_zona"),
        "utenti_lista": Utente.objects.filter(ruolo="utente"),
    }
    return render(request, "core/dashboard_amministrazione.html", context)


@csrf_exempt
def api_admin_sanzione(request):
    admin = get_current_user(request)
    if (
        not admin
        or admin.ruolo != Utente.Ruolo.AMMINISTRAZIONE
        or request.method != "POST"
    ):
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_utente = data.get("id_utente")
    azione = data.get("azione")

    try:
        utente_target = Utente.objects.get(id_utente=int(id_utente))
        if azione == "avvisa":
            GestAutenticazione.applicaRestrizione(
                utente_target, 0, "Avviso per infrazione in zona vietata", admin
            )
        elif azione == "sospendi":
            GestAutenticazione.applicaRestrizione(
                utente_target, 3, "Sospensione 3gg per infrazione grave", admin
            )

        return JsonResponse({"success": True})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_admin_zona(request):
    admin = get_current_user(request)
    if (
        not admin
        or admin.ruolo != Utente.Ruolo.AMMINISTRAZIONE
        or request.method != "POST"
    ):
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    try:
        id_zona = data.get("id_zona")
        obbligo_termine_corsa = data.get("obbligo_termine_corsa", False)

        if id_zona:
            zona = ZonaUrbana.objects.get(id_zona=id_zona)
            zona.nome_zona = data.get("nome_zona", zona.nome_zona)
            zona.tipo_restrizione = data.get("tipo_restrizione", zona.tipo_restrizione)
            zona.limite_densita = data.get("limite_densita", zona.limite_densita)
            zona.limite_velocita = data.get("limite_velocita", zona.limite_velocita)
            zona.data_inizio = (
                data.get("data_inizio", zona.data_inizio) or timezone.now()
            )
            zona.data_fine = data.get("data_fine", zona.data_fine) or None
            zona.incentivo_offerto = data.get(
                "incentivo_offerto", zona.incentivo_offerto
            )
            zona.obbligo_termine_corsa = obbligo_termine_corsa
            zona.coordinate_perim = data.get("coordinate_perim", zona.coordinate_perim)
            zona.save()
        else:
            zona = ZonaUrbana.objects.create(
                nome_zona=data.get("nome_zona", "Zona senza nome"),
                tipo_restrizione=data.get("tipo_restrizione"),
                limite_densita=data.get("limite_densita"),
                limite_velocita=data.get("limite_velocita"),
                is_attiva=True,
                data_inizio=data.get("data_inizio") or timezone.now(),
                data_fine=data.get("data_fine") or None,
                incentivo_offerto=data.get("incentivo_offerto"),
                obbligo_termine_corsa=obbligo_termine_corsa,
                coordinate_perim=data.get(
                    "coordinate_perim", '{"type":"Polygon","coordinates":[]}'
                ),
            )

            # UC-15: Avvisa il personale operativo solo se è nuova e cantiere/ztl
            if zona.tipo_restrizione in ["cantiere", "ztl"]:
                from .models import TicketAssistenza, MessaggioTicket

                ticket = TicketAssistenza.objects.create(
                    id_utente=admin,
                    categoria=TicketAssistenza.CategoriaTicket.ALTRO,
                    stato=TicketAssistenza.StatoTicket.APERTO,
                )
                MessaggioTicket.objects.create(
                    id_ticket=ticket,
                    mittente=MessaggioTicket.Mittente.UTENTE,
                    testo=f"Nuova Zona Interdetta creata: {zona.nome_zona}. Verifica l'area.",
                    timestamp=timezone.now(),
                )

        return JsonResponse(
            {
                "success": True,
                "zona": {
                    "id": zona.id_zona,
                    "nome": zona.nome_zona,
                    "tipo": zona.get_tipo_restrizione_display(),
                },
            }
        )
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_admin_elimina_zona(request):
    admin = get_current_user(request)
    if (
        not admin
        or admin.ruolo != Utente.Ruolo.AMMINISTRAZIONE
        or request.method != "POST"
    ):
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_zona = data.get("id_zona")
    try:
        zona = ZonaUrbana.objects.get(id_zona=int(id_zona))
        zona.delete()
        return JsonResponse({"success": True})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_admin_report(request):
    """UC-16: Report mensile corse"""
    admin = get_current_user(request)
    if not admin or admin.ruolo != Utente.Ruolo.AMMINISTRAZIONE:
        return JsonResponse({"success": False})

    mese = int(request.GET.get("mese", timezone.now().month))
    anno = int(request.GET.get("anno", timezone.now().year))
    zona = request.GET.get("zona", "")

    report = GestCorsa.generaReport(mese, anno, zona)
    return JsonResponse({"success": True, "report": report})


# ==========================================
# API NUOVE — Funzionalità mancanti
# ==========================================


@csrf_exempt
def api_admin_simula_infrazioni(request):
    """UC-19: Simula il controllo GPS per mezzi in infrazione"""
    admin = get_current_user(request)
    if (
        not admin
        or admin.ruolo != Utente.Ruolo.AMMINISTRAZIONE
        or request.method != "POST"
    ):
        return JsonResponse({"success": False})

    try:
        generate = GestCorsa.verificaInfrazioniFlotta()
        return JsonResponse({"success": True, "infrazioni_generate": generate})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_applica_promozione(request):
    """IF-UT.14: Applicare promozione alla corsa"""
    utente = get_current_user(request)
    if not utente or request.method != "POST":
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    codice_testo = data.get("codice", "").strip().upper()
    id_corsa = data.get("id_corsa")

    try:
        # Trova il codice promozionale
        codice = CodicePromozionale.objects.get(codice_testo__iexact=codice_testo)
        campagna = codice.id_campagna

        # Verifica che la campagna non sia scaduta
        if campagna.data_scadenza < timezone.now():
            return JsonResponse({"success": False, "error": "Promozione scaduta."})

        # Verifica max utilizzi totali
        utilizzi_totali = UtilizzoPromozione.objects.filter(id_codice=codice).count()
        if codice.max_utilizzi_tot and utilizzi_totali >= codice.max_utilizzi_tot:
            return JsonResponse(
                {"success": False, "error": "Codice promozionale esaurito."}
            )

        # Verifica che l'utente non l'abbia già usato
        gia_usato = UtilizzoPromozione.objects.filter(
            id_utente=utente, id_codice=codice
        ).exists()
        if gia_usato:
            return JsonResponse(
                {"success": False, "error": "Hai già utilizzato questo codice."}
            )

        # Registra l'utilizzo
        corsa_obj = None
        if id_corsa:
            try:
                corsa_obj = Corsa.objects.get(id_corsa=int(id_corsa))
            except Corsa.DoesNotExist:
                pass

        UtilizzoPromozione.objects.create(
            id_utente=utente, id_codice=codice, id_corsa=corsa_obj
        )

        return JsonResponse(
            {
                "success": True,
                "promo": {
                    "nome": campagna.nome,
                    "tipo_sconto": campagna.tipo_sconto,
                    "valore": float(campagna.valore_sconto),
                },
            }
        )
    except CodicePromozionale.DoesNotExist:
        return JsonResponse(
            {"success": False, "error": "Codice promozionale non valido."}
        )
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_calcola_percorso(request):
    """UC-06: CalcolarePercorsoOttimale"""
    utente = get_current_user(request)
    if not utente or request.method != "POST":
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_mezzo = data.get("id_mezzo")
    destinazione = data.get("destinazione", {})

    try:
        risultato = GestCorsa.calcolaPercorso(int(id_mezzo), destinazione)
        return JsonResponse(
            {"success": risultato.get("success", False), "percorso": risultato}
        )
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_operatore_area_parcheggio(request):
    """UC-21: ConfigurareAreeParcheggioEIncentivi (IF-OP.02 + IF-OP.04)"""
    operatore = get_current_user(request)
    if (
        not operatore
        or operatore.ruolo != Utente.Ruolo.OPERATORE
        or request.method != "POST"
    ):
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    azione = data.get("azione")  # 'crea' o 'aggiorna_incentivo'

    try:
        if azione == "crea":
            # IF-OP.02: Crea nuova area di parcheggio
            zona = ZonaUrbana.objects.create(
                nome_zona=data.get("nome_zona", "Area Parcheggio"),
                tipo_restrizione="area_parcheggio",
                coordinate_perim=data.get(
                    "coordinate_perim", '{"type":"Polygon","coordinates":[]}'
                ),
                is_attiva=True,
                obbligo_termine_corsa=True,
                incentivo_offerto=data.get("incentivo", 0),
                data_inizio=timezone.now(),
            )
            return JsonResponse(
                {
                    "success": True,
                    "zona": {
                        "id": zona.id_zona,
                        "nome": zona.nome_zona,
                        "incentivo": (
                            float(zona.incentivo_offerto)
                            if zona.incentivo_offerto
                            else 0
                        ),
                    },
                }
            )
        elif azione == "aggiorna_incentivo":
            # IF-OP.04: Aggiorna il bonus parcheggio
            id_zona = data.get("id_zona")
            incentivo = data.get("incentivo", 0)
            zona = ZonaUrbana.objects.get(
                id_zona=int(id_zona), tipo_restrizione="area_parcheggio"
            )
            zona.incentivo_offerto = Decimal(str(incentivo))
            zona.save()
            return JsonResponse({"success": True})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@csrf_exempt
def api_notifica_infrazione_letta(request):
    """IF-AP.05: Segna le notifiche infrazione come lette"""
    admin = get_current_user(request)
    if (
        not admin
        or admin.ruolo != Utente.Ruolo.AMMINISTRAZIONE
        or request.method != "POST"
    ):
        return JsonResponse({"success": False})

    data = json.loads(request.body)
    id_infrazione = data.get("id_infrazione")

    try:
        if id_infrazione:
            # Segna una singola infrazione come letta
            infrazione = InfrazioneZona.objects.get(id_infrazione=int(id_infrazione))
            infrazione.notificata = True
            infrazione.save()
        else:
            # Segna tutte come lette
            InfrazioneZona.objects.filter(notificata=False).update(notificata=True)
        return JsonResponse({"success": True})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})
