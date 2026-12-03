"""
VerdeVia — Controller Layer (Service Layer)
===========================================
Contiene le 5 classi di business logic (Controller) estratte dal
Diagramma delle Classi del documento Sprint Finale.
"""

from decimal import Decimal
from django.db import models
from django.utils import timezone
from .models import (
    Utente,
    Mezzo,
    Corsa,
    ZonaUrbana,
    SegnalazioneGuasto,
    TicketAssistenza,
    MessaggioTicket,
    MetodoPagamento,
    LogDisciplinare,
    InfrazioneZona,
    Prenotazione,
    SostaTemporanea,
    CampagnaPromozionale,
    CodicePromozionale,
    UtilizzoPromozione,
    Tariffa,
)


class GestAutenticazione:
    """Controller per la gestione degli account, login e sanzioni."""

    sessioneAttiva = False

    @classmethod
    def login(cls, username: str, password: str):
        # Nota: username corrisponde all'email nell'entità Utente
        try:
            utente = Utente.objects.get(email=username, password_hash=password)
            if utente.stato_account == Utente.StatoAccount.ATTIVO:
                cls.sessioneAttiva = True
            return utente
        except Utente.DoesNotExist:
            return None

    @classmethod
    def logout(cls) -> None:
        cls.sessioneAttiva = False

    @classmethod
    def applicaRestrizione(
        cls, utente: Utente, durata: int, motivazione: str, operatore: Utente
    ) -> None:
        """
        Applica una sanzione disciplinare. Implementato secondo DS-13.
        durata = 0 → avviso (nessun cambio stato)
        durata > 0 → sospensione temporanea
        durata = None → blocco definitivo
        """
        # Determina il tipo azione
        if durata is None:
            tipo_azione = LogDisciplinare.TipoAzione.BLOCCO_ACCOUNT
        elif durata == 0:
            tipo_azione = LogDisciplinare.TipoAzione.AVVISO
        else:
            tipo_azione = LogDisciplinare.TipoAzione.SOSPENSIONE

        # Creazione del log append-only
        LogDisciplinare.objects.create(
            id_utente=utente,
            id_operatore=operatore,
            tipo_azione=tipo_azione,
            motivazione=motivazione,
            durata_giorni=durata if durata and durata > 0 else None,
            timestamp_azione=timezone.now(),
        )

        # Aggiornamento stato utente
        if tipo_azione == LogDisciplinare.TipoAzione.BLOCCO_ACCOUNT:
            utente.stato_account = Utente.StatoAccount.BLOCCATO
            utente.save()
        elif tipo_azione == LogDisciplinare.TipoAzione.SOSPENSIONE:
            utente.stato_account = Utente.StatoAccount.SOSPESO
            utente.save()
        # AVVISO: non cambia lo stato dell'account


class GestCorsa:
    """Controller per la ricerca, prenotazione, e ciclo di vita della Corsa."""

    idCorsaCorrente = None

    @classmethod
    def cercaMezziVicini(cls, posizione: dict, raggio: int) -> list:
        # Nella realtà si userebbe PostGIS, qui simuliamo una query
        # ritornando mezzi disponibili.
        return list(Mezzo.objects.filter(stato_mezzo=Mezzo.StatoMezzo.DISPONIBILE))

    @classmethod
    def prenotaMezzo(cls, mezzo: Mezzo, utente: Utente) -> bool:
        if mezzo.stato_mezzo != Mezzo.StatoMezzo.DISPONIBILE:
            return False

        # Creazione prenotazione
        Prenotazione.objects.create(
            id_utente=utente,
            id_mezzo=mezzo,
            timestamp_creazione=timezone.now(),
            timestamp_scadenza=timezone.now() + timezone.timedelta(minutes=15),
            stato=Prenotazione.StatoPrenotazione.ATTIVA,
        )

        mezzo.stato_mezzo = Mezzo.StatoMezzo.PRENOTATO
        mezzo.save()
        return True

    @classmethod
    def sbloccaMezzo(cls, idMezzo: int, codice: str) -> bool:
        # Simulazione dello sblocco fisico e inizio corsa
        try:
            mezzo = Mezzo.objects.get(id_mezzo=idMezzo)
            if mezzo.stato_mezzo in [
                Mezzo.StatoMezzo.DISPONIBILE,
                Mezzo.StatoMezzo.PRENOTATO,
            ]:
                mezzo.stato_mezzo = Mezzo.StatoMezzo.IN_USO
                mezzo.save()
                return True
            return False
        except Mezzo.DoesNotExist:
            return False

    @classmethod
    def stimaCosto(
        cls, idMezzo: int, destinazione: dict, utente: Utente = None
    ) -> dict:
        """
        UC-05: Calcola la stima del costo della corsa.
        Include eventuali promozioni associate all'utente.
        """
        try:
            mezzo = Mezzo.objects.get(id_mezzo=idMezzo)
            import math

            lat1 = float(mezzo.latitudine)
            lon1 = float(mezzo.longitudine)
            lat2 = float(destinazione.get("lat", lat1))
            lon2 = float(destinazione.get("lon", lon1))

            # Haversine semplificata per distanza in km
            R = 6371
            dlat = math.radians(lat2 - lat1)
            dlon = math.radians(lon2 - lon1)
            a = (
                math.sin(dlat / 2) ** 2
                + math.cos(math.radians(lat1))
                * math.cos(math.radians(lat2))
                * math.sin(dlon / 2) ** 2
            )
            c = 2 * math.asin(math.sqrt(a))
            distanza_km = R * c

            # Tariffa per tipo mezzo (€/min) — prova prima dalla tabella TARIFFA
            tariffa_obj = (
                Tariffa.objects.filter(
                    tipologia_mezzo=mezzo.tipologia, valida_da__lte=timezone.now()
                )
                .filter(
                    models.Q(valida_a__isnull=True)
                    | models.Q(valida_a__gte=timezone.now())
                )
                .order_by("-valida_da")
                .first()
            )

            if tariffa_obj:
                tariffa = float(tariffa_obj.costo_minuto)
            else:
                tariffe_default = {
                    "monopattino": 0.15,
                    "bicicletta_elettrica": 0.12,
                    "scooter": 0.25,
                }
                tariffa = tariffe_default.get(mezzo.tipologia, 0.20)

            # Velocità media per tipo mezzo (km/h)
            velocita = {"monopattino": 15, "bicicletta_elettrica": 20, "scooter": 30}
            vel = velocita.get(mezzo.tipologia, 15)

            # Tempo stimato in minuti
            tempo_min = max(1, int((distanza_km / vel) * 60))
            costo_base = round(tempo_min * tariffa, 2)

            # UC-05 passo 3: Includi promozioni associate all'utente
            costo_finale = costo_base
            promo_applicata = None
            if utente:
                costo_finale, promo_applicata = GestPagamento.calcolaCostoConPromozione(
                    Decimal(str(costo_base)), utente, tempo_min
                )
                costo_finale = float(costo_finale)

            return {
                "distanza_km": round(distanza_km, 2),
                "tempo_stimato_min": tempo_min,
                "tariffa_minuto": tariffa,
                "costo_base": costo_base,
                "costo_stimato": round(costo_finale, 2),
                "sconto_applicato": round(costo_base - costo_finale, 2),
                "promo_nome": promo_applicata,
                "tipologia": mezzo.tipologia,
            }
        except Mezzo.DoesNotExist:
            return {}

    @classmethod
    def calcolaPercorso(cls, idMezzo: int, destinazione: dict) -> dict:
        """
        UC-06: Calcola il percorso ottimale dalla posizione del mezzo alla
        destinazione, escludendo zone interdette (ZTL, cantieri).
        Flusso alternativo 2a: destinazione in area con restrizione parziale.
        Flusso alternativo 2b: nessun percorso valido disponibile.
        """
        import math

        try:
            mezzo = Mezzo.objects.get(id_mezzo=idMezzo)
            lat1 = float(mezzo.latitudine)
            lon1 = float(mezzo.longitudine)
            lat2 = float(destinazione.get("lat", lat1))
            lon2 = float(destinazione.get("lon", lon1))

            # Recupera zone interdette attive (escluse aree parcheggio)
            from django.db.models import Q
            from django.utils import timezone

            zone_attive = ZonaUrbana.objects.filter(
                Q(data_fine__isnull=True) | Q(data_fine__gt=timezone.now()),
                is_attiva=True,
                tipo_restrizione__in=["ztl", "cantiere", "zona_sensibile"],
            )

            # Verifica se la destinazione cade in una zona con restrizione
            zona_bloccante = None
            for zona in zone_attive:
                try:
                    import json

                    coords = json.loads(zona.coordinate_perim)
                    # Controllo semplificato: se la zona ha un centro e raggio
                    if coords.get("center"):
                        zc_lat = coords["center"]["lat"]
                        zc_lon = coords["center"]["lon"]
                        raggio = coords.get("radius", 0.5)  # km
                        R = 6371
                        dlat = math.radians(lat2 - zc_lat)
                        dlon = math.radians(lon2 - zc_lon)
                        a = (
                            math.sin(dlat / 2) ** 2
                            + math.cos(math.radians(zc_lat))
                            * math.cos(math.radians(lat2))
                            * math.sin(dlon / 2) ** 2
                        )
                        c = 2 * math.asin(math.sqrt(a))
                        dist_km = R * c
                        if dist_km <= raggio:
                            zona_bloccante = zona
                            break
                except (json.JSONDecodeError, KeyError, TypeError):
                    continue

            # Calcola distanza Haversine
            R = 6371
            dlat = math.radians(lat2 - lat1)
            dlon = math.radians(lon2 - lon1)
            a = (
                math.sin(dlat / 2) ** 2
                + math.cos(math.radians(lat1))
                * math.cos(math.radians(lat2))
                * math.sin(dlon / 2) ** 2
            )
            c = 2 * math.asin(math.sqrt(a))
            distanza_km = R * c

            avviso = None
            suggerimento_veicolo = None
            percorso_coords = []

            if zona_bloccante:
                import json

                coords = json.loads(zona_bloccante.coordinate_perim)
                zc_lat = coords["center"]["lat"]
                zc_lon = coords["center"]["lon"]
                raggio = coords.get("radius", 0.5)

                if zona_bloccante.tipo_restrizione in ["ztl", "zona_sensibile"]:
                    # 2a: Restrizione parziale — percorso fino al punto accessibile
                    avviso = (
                        f"La destinazione si trova in una {zona_bloccante.get_tipo_restrizione_display()}"
                        f" ({zona_bloccante.nome_zona}). Il percorso arriva al punto accessibile più vicino."
                    )

                    # Calcolo del punto accessibile tramite ricerca binaria sul segmento
                    low, high = 0.0, 1.0
                    for _ in range(20):
                        mid = (low + high) / 2
                        m_lat = lat1 + (lat2 - lat1) * mid
                        m_lon = lon1 + (lon2 - lon1) * mid

                        dlat_m = math.radians(m_lat - zc_lat)
                        dlon_m = math.radians(m_lon - zc_lon)
                        a_m = (
                            math.sin(dlat_m / 2) ** 2
                            + math.cos(math.radians(zc_lat))
                            * math.cos(math.radians(m_lat))
                            * math.sin(dlon_m / 2) ** 2
                        )
                        dist_m = 6371 * (2 * math.asin(math.sqrt(a_m)))

                        if dist_m < raggio:
                            high = mid
                        else:
                            low = mid

                    # Nuovo punto finale (il punto accessibile più vicino)
                    lat2 = lat1 + (lat2 - lat1) * low
                    lon2 = lon1 + (lon2 - lon1) * low

                    # Ricalcola distanza corretta
                    dlat = math.radians(lat2 - lat1)
                    dlon = math.radians(lon2 - lon1)
                    a = (
                        math.sin(dlat / 2) ** 2
                        + math.cos(math.radians(lat1))
                        * math.cos(math.radians(lat2))
                        * math.sin(dlon / 2) ** 2
                    )
                    distanza_km = 6371 * (2 * math.asin(math.sqrt(a)))

                elif zona_bloccante.tipo_restrizione == "cantiere":
                    # 2b: Nessun percorso valido — suggerisci altro veicolo
                    avviso = (
                        f"Impossibile raggiungere la destinazione: area cantiere attivo"
                        f" ({zona_bloccante.nome_zona})."
                    )
                    suggerimento_veicolo = (
                        "bicicletta_elettrica"
                        if mezzo.tipologia != "bicicletta_elettrica"
                        else "monopattino"
                    )
                    # percorso_coords rimane vuoto e la distanza rimane invariata, ma la mappa non disegnerà la rotta

            # Velocità e tempo per tipo mezzo
            velocita = {"monopattino": 15, "bicicletta_elettrica": 20, "scooter": 30}
            vel = velocita.get(mezzo.tipologia, 15)
            tempo_min = max(1, int((distanza_km / vel) * 60))

            # Genera le coordinate intermedie per il tracciato sulla mappa (solo se c'è un percorso)
            if not zona_bloccante or zona_bloccante.tipo_restrizione != "cantiere":
                num_punti = 5
                for i in range(num_punti + 1):
                    frac = i / num_punti
                    percorso_coords.append(
                        [lat1 + (lat2 - lat1) * frac, lon1 + (lon2 - lon1) * frac]
                    )

            return {
                "success": True,
                "partenza": {"lat": lat1, "lon": lon1},
                "destinazione": {"lat": lat2, "lon": lon2},
                "distanza_km": round(distanza_km, 2),
                "tempo_stimato_min": tempo_min,
                "percorso_coords": percorso_coords,
                "avviso": avviso,
                "suggerimento_veicolo": suggerimento_veicolo,
                "zone_escluse": [z.nome_zona for z in zone_attive],
            }
        except Mezzo.DoesNotExist:
            return {"success": False, "errore": "Mezzo non trovato"}

    @classmethod
    def terminaCorsa(
        cls, corsa: Corsa, posizione: dict, forza_chiusura: bool = False
    ) -> dict:
        """
        Gestisce la fine della corsa, calcolo costo e richiesta addebito.
        Restituisce il riepilogo della corsa per il frontend.
        Implementato secondo DS-07.
        """
        import json

        lat = float(posizione.get("lat", corsa.id_mezzo.latitudine))
        lon = float(posizione.get("lon", corsa.id_mezzo.longitudine))

        # UC-07 Flusso 2a: Verifica se la posizione è valida per il rilascio
        from django.db.models import Q
        from django.utils import timezone
        import math
        zone_attive = ZonaUrbana.objects.filter(
            Q(data_fine__isnull=True) | Q(data_fine__gt=timezone.now()), is_attiva=True
        )
        zona_vietata = None
        aree_parcheggio = []
        obbligo_globale = False
        area_parcheggio_attuale = None

        for zona in zone_attive:
            if zona.obbligo_termine_corsa:
                obbligo_globale = True

            try:
                coords = json.loads(zona.coordinate_perim)
                if coords.get("center"):
                    zc_lat = coords["center"]["lat"]
                    zc_lon = coords["center"]["lon"]
                    raggio = coords.get("radius", 0.5)

                    dlat = math.radians(lat - zc_lat)
                    dlon = math.radians(lon - zc_lon)
                    a = (
                        math.sin(dlat / 2) ** 2
                        + math.cos(math.radians(zc_lat))
                        * math.cos(math.radians(lat))
                        * math.sin(dlon / 2) ** 2
                    )
                    dist_km = 6371 * (2 * math.asin(math.sqrt(a)))

                    if zona.tipo_restrizione == "area_parcheggio":
                        aree_parcheggio.append((zona, dist_km))
                        if dist_km <= raggio:
                            area_parcheggio_attuale = zona
                    elif dist_km <= raggio and zona.tipo_restrizione in [
                        "ztl",
                        "cantiere",
                        "zona_sensibile",
                    ]:
                        zona_vietata = zona
            except Exception:
                continue

        if not forza_chiusura:
            if zona_vietata:
                # Flusso 2a: Posizione non valida
                if aree_parcheggio:
                    aree_parcheggio.sort(key=lambda x: x[1])
                    closest = aree_parcheggio[0][0]
                    msg = f"Posizione non valida per il rilascio (ti trovi in {zona_vietata.get_tipo_restrizione_display()}). L'area idonea più vicina è: {closest.nome_zona}."
                else:
                    msg = f"Posizione non valida per il rilascio (ti trovi in {zona_vietata.get_tipo_restrizione_display()}). Spostati in un'area consentita."
                return {"success": False, "errore": msg}

            # UC-21: Enforcement Obbligo Parcheggio
            if obbligo_globale and not area_parcheggio_attuale:
                return {
                    "success": False,
                    "errore": "Termine corsa consentito ESCLUSIVAMENTE all'interno delle Aree di Parcheggio designate. Spostati verso un'Area di Parcheggio.",
                }

            # UC-20: Controllo Limite Densità
            zona_attuale = area_parcheggio_attuale if area_parcheggio_attuale else None
            if not zona_attuale:
                # Cerca un'altra zona neutra (es. non vietata ma con limiti di densità, se esistono)
                for zona in zone_attive:
                    if zona.tipo_restrizione not in [
                        "ztl",
                        "cantiere",
                        "zona_sensibile",
                        "area_parcheggio",
                    ]:
                        try:
                            coords = json.loads(zona.coordinate_perim)
                            if coords.get("center"):
                                zc_lat = coords["center"]["lat"]
                                zc_lon = coords["center"]["lon"]
                                raggio = coords.get("radius", 0.5)
                                dlat = math.radians(lat - zc_lat)
                                dlon = math.radians(lon - zc_lon)
                                a = (
                                    math.sin(dlat / 2) ** 2
                                    + math.cos(math.radians(zc_lat))
                                    * math.cos(math.radians(lat))
                                    * math.sin(dlon / 2) ** 2
                                )
                                dist_km = 6371 * (2 * math.asin(math.sqrt(a)))
                                if dist_km <= raggio:
                                    zona_attuale = zona
                                    break
                        except Exception:
                            continue

            if (
                zona_attuale
                and zona_attuale.limite_densita is not None
                and zona_attuale.limite_densita > 0
            ):
                count_mezzi = 0
                mezzi_disponibili = Mezzo.objects.filter(
                    stato_mezzo=Mezzo.StatoMezzo.DISPONIBILE
                )
                coords = json.loads(zona_attuale.coordinate_perim)
                for m in mezzi_disponibili:
                    zc_lat = coords["center"]["lat"]
                    zc_lon = coords["center"]["lon"]
                    raggio = coords.get("radius", 0.5)
                    dlat = math.radians(float(m.latitudine) - zc_lat)
                    dlon = math.radians(float(m.longitudine) - zc_lon)
                    a = (
                        math.sin(dlat / 2) ** 2
                        + math.cos(math.radians(zc_lat))
                        * math.cos(math.radians(float(m.latitudine)))
                        * math.sin(dlon / 2) ** 2
                    )
                    d_km = 6371 * (2 * math.asin(math.sqrt(a)))
                    if d_km <= raggio:
                        count_mezzi += 1

                if count_mezzi >= zona_attuale.limite_densita:
                    msg = "Impossibile parcheggiare: questa zona ha raggiunto il limite massimo di densità (accumulo mezzi). Spostati in un'altra area."
                    return {"success": False, "errore": msg}

        corsa.stato_corsa = Corsa.StatoCorsa.TERMINATA
        corsa.fine_corsa = timezone.now()

        # Calcolo durata in minuti
        durata_totale_sec = (corsa.fine_corsa - corsa.inizio_corsa).total_seconds()
        soste = SostaTemporanea.objects.filter(id_corsa=corsa)
        tempo_sosta_sec = 0
        for sosta in soste:
            if sosta.fine_sosta:
                tempo_sosta_sec += (
                    sosta.fine_sosta - sosta.inizio_sosta
                ).total_seconds()

        durata_effettiva_sec = durata_totale_sec - tempo_sosta_sec
        minuti = max(1, int(durata_effettiva_sec / 60))

        importo_base = round(minuti * float(corsa.tariffa_applicata), 2)
        importo = importo_base

        # UC-21: Applica l'incentivo parcheggio se siamo in un'area di parcheggio
        sconto_applicato = 0
        if area_parcheggio_attuale and area_parcheggio_attuale.incentivo_offerto:
            sconto_applicato = float(area_parcheggio_attuale.incentivo_offerto)
            importo = round(max(0.0, importo - sconto_applicato), 2)

        corsa.importo_totale = importo
        corsa.save()

        # Aggiorna il mezzo
        mezzo = corsa.id_mezzo
        mezzo.stato_mezzo = Mezzo.StatoMezzo.DISPONIBILE
        mezzo.latitudine = lat
        mezzo.longitudine = lon
        mezzo.save()

        # UC-07 Flusso 5a: Effettua l'addebito e gestisce fallimento
        esito_addebito = GestPagamento.addebitaCorsa(corsa.id_utente.id_utente, importo)

        pagamento_fallito = False
        if importo > 50 or not esito_addebito:
            GestAutenticazione.applicaRestrizione(
                corsa.id_utente, 0, "Pagamento fallito per corsa terminata", None
            )
            pagamento_fallito = True
            utente = corsa.id_utente
            utente.stato_account = Utente.StatoAccount.SOSPESO
            utente.save()

        # Restituisci riepilogo
        return {
            "success": True,
            "pagamento_fallito": pagamento_fallito,
            "durata_minuti": minuti,
            "importo_totale": importo,
            "tariffa_applicata": float(corsa.tariffa_applicata),
            "soste_effettuate": soste.count(),
            "id_corsa": corsa.id_corsa,
        }

    @classmethod
    def bloccaMezzoRemoto(cls, idMezzo: int) -> bool:
        try:
            mezzo = Mezzo.objects.get(id_mezzo=idMezzo)
            mezzo.stato_mezzo = Mezzo.StatoMezzo.BLOCCATO
            mezzo.save()
            return True
        except Mezzo.DoesNotExist:
            return False

    @classmethod
    def dettaglioCorsa(cls, idCorsa: int) -> dict:
        try:
            from .models import TracciaGps

            corsa = Corsa.objects.get(id_corsa=idCorsa)
            mezzo = corsa.id_mezzo

            # Recupera la posizione esatta di rilascio da TracciaGps
            lat_rilascio = float(mezzo.latitudine)
            lon_rilascio = float(mezzo.longitudine)

            if corsa.stato_corsa in [
                Corsa.StatoCorsa.TERMINATA,
                Corsa.StatoCorsa.ANNULLATA,
            ]:
                ultima_traccia = (
                    TracciaGps.objects.filter(id_corsa=corsa)
                    .order_by("-timestamp")
                    .first()
                )
                if ultima_traccia:
                    lat_rilascio = float(ultima_traccia.latitudine)
                    lon_rilascio = float(ultima_traccia.longitudine)

            return {
                "id": corsa.id_corsa,
                "stato": corsa.stato_corsa,
                "importo": float(corsa.importo_totale) if corsa.importo_totale else 0,
                "inizio": (
                    corsa.inizio_corsa.isoformat() if corsa.inizio_corsa else None
                ),
                "fine": corsa.fine_corsa.isoformat() if corsa.fine_corsa else None,
                "lat_rilascio": lat_rilascio,
                "lng_rilascio": lon_rilascio,
                "mezzo_tipologia": mezzo.tipologia,
                "mezzo_id": mezzo.id_mezzo,
            }
        except Corsa.DoesNotExist:
            return {}

    @classmethod
    def generaReport(cls, mese: int, anno: int, idZona: str = "") -> dict:
        """Genera report mensile delle corse completate."""
        from django.db.models import Sum
        import json
        import math

        # Filtra corse del mese/anno
        corse = Corsa.objects.filter(
            stato_corsa="terminata", inizio_corsa__month=mese, inizio_corsa__year=anno
        )

        # Filtro Geografico se richiesto
        if idZona:
            try:
                zona = ZonaUrbana.objects.get(id_zona=int(idZona))
                coords = json.loads(zona.coordinate_perim)
                if coords.get("type") == "Circle" and coords.get("center"):
                    zc_lat = coords["center"]["lat"]
                    zc_lon = coords["center"]["lon"]
                    raggio = coords.get("radius", 0.5)

                    # Filtriamo in python (su piccoli numeri) per assenza di PostGIS
                    corse_filtrate = []
                    R = 6371
                    for c in corse:
                        lat_mezzo = float(c.id_mezzo.latitudine)
                        lon_mezzo = float(c.id_mezzo.longitudine)
                        dlat = math.radians(lat_mezzo - zc_lat)
                        dlon = math.radians(lon_mezzo - zc_lon)
                        a = (
                            math.sin(dlat / 2) ** 2
                            + math.cos(math.radians(zc_lat))
                            * math.cos(math.radians(lat_mezzo))
                            * math.sin(dlon / 2) ** 2
                        )
                        dist = 2 * math.asin(math.sqrt(a)) * R
                        if dist <= raggio:
                            corse_filtrate.append(c.id_corsa)
                    corse = corse.filter(id_corsa__in=corse_filtrate)
            except Exception:
                pass

        totale = corse.count()
        importo_tot = corse.aggregate(Sum("importo_totale"))["importo_totale__sum"] or 0

        # Per tipologia mezzo
        dettaglio_tipo = {}
        for tipo_display, tipo_label in Mezzo.Tipologia.choices:
            c_tipo = corse.filter(id_mezzo__tipologia=tipo_display)
            corse_tipo = c_tipo.count()
            ricavo_tipo = (
                c_tipo.aggregate(Sum("importo_totale"))["importo_totale__sum"] or 0
            )
            if corse_tipo > 0:
                dettaglio_tipo[tipo_display] = {
                    "corse": corse_tipo,
                    "ricavo": float(ricavo_tipo),
                }

        return {
            "mese": mese,
            "anno": anno,
            "corse_totali": totale,
            "importo_totale": float(importo_tot),
            "dettaglio_tipo": dettaglio_tipo,
        }

    @classmethod
    def verificaInfrazioniFlotta(cls) -> int:
        """UC-19: Simula il rilevamento automatico GPS di mezzi in zone vietate."""
        from django.db.models import Q
        from django.utils import timezone
        import json
        import math
        import random
        import datetime

        # Prende le zone vietate attive (inclusa zona_sensibile per test)
        zone_vietate = ZonaUrbana.objects.filter(
            Q(data_fine__isnull=True) | Q(data_fine__gt=timezone.now()),
            is_attiva=True,
            tipo_restrizione__in=["ztl", "cantiere", "zona_sensibile"],
        )

        # Ai fini della simulazione demo, controlliamo sia i mezzi IN_USO che quelli DISPONIBILI
        # (in un ambiente reale un mezzo disponibile in ZTL sarebbe un errore dell'operatore, ma qui ci fa comodo per testare senza dover avviare per forza una corsa)
        mezzi = Mezzo.objects.filter(
            stato_mezzo__in=[Mezzo.StatoMezzo.IN_USO, Mezzo.StatoMezzo.DISPONIBILE]
        )
        infrazioni_generate = 0

        for mezzo in mezzi:
            lat = float(mezzo.latitudine)
            lon = float(mezzo.longitudine)

            for zona in zone_vietate:
                try:
                    coords = json.loads(zona.coordinate_perim)
                    if coords.get("type") == "Circle" and coords.get("center"):
                        zc_lat = coords["center"]["lat"]
                        zc_lon = coords["center"]["lon"]
                        raggio = coords.get("radius", 0.5)

                        dlat = math.radians(lat - zc_lat)
                        dlon = math.radians(lon - zc_lon)
                        a = (
                            math.sin(dlat / 2) ** 2
                            + math.cos(math.radians(zc_lat))
                            * math.cos(math.radians(lat))
                            * math.sin(dlon / 2) ** 2
                        )
                        dist = 6371 * (2 * math.asin(math.sqrt(a)))

                        if dist <= raggio:
                            # Il mezzo è in zona vietata! Generiamo infrazione.
                            # Verifichiamo se esiste già un'infrazione recente (ultime 2h)
                            recente = InfrazioneZona.objects.filter(
                                id_mezzo=mezzo,
                                id_zona=zona,
                                timestamp__gte=timezone.now()
                                - datetime.timedelta(hours=2),
                            ).exists()

                            if not recente:
                                tempo_permanenza = random.randint(
                                    5, 45
                                )  # Simuliamo un po' di permanenza
                                InfrazioneZona.objects.create(
                                    id_mezzo=mezzo,
                                    id_zona=zona,
                                    timestamp=timezone.now(),
                                    tempo_permanenza=tempo_permanenza,
                                    notificata=False,
                                )
                                infrazioni_generate += 1
                                break
                except Exception:
                    continue

        return infrazioni_generate


class GestPagamento:
    """Controller per la gestione dei pagamenti e dei metodi associati."""

    @classmethod
    def aggiungiMetodoPagamento(cls, idUtente: int, datiMetodo: str, tipo: str) -> bool:
        try:
            utente = Utente.objects.get(id_utente=idUtente)
            MetodoPagamento.objects.create(
                id_utente=utente,
                tipo=tipo,
                riferimento_cifrato=datiMetodo,
                is_predefinito=False,
            )
            return True
        except Utente.DoesNotExist:
            return False

    @classmethod
    def rimuoviMetodoPagamento(cls, utente: Utente, pagamento: MetodoPagamento) -> dict:
        if pagamento.id_utente != utente:
            return {"success": False, "errore": "Non autorizzato."}

        # Non rimuovere se è l'unico
        if MetodoPagamento.objects.filter(id_utente=utente).count() <= 1:
            return {
                "success": False,
                "errore": "Devi avere almeno un metodo di pagamento salvato.",
            }

        # UC-08 Flusso 2a: Validazione vincoli
        if utente.stato_account == Utente.StatoAccount.SOSPESO:
            return {
                "success": False,
                "errore": "Impossibile rimuovere il metodo: hai pagamenti in sospeso.",
            }

        if Corsa.objects.filter(
            id_utente=utente, stato_corsa=Corsa.StatoCorsa.IN_CORSO
        ).exists():
            return {
                "success": False,
                "errore": "Impossibile rimuovere il metodo: hai una corsa attualmente in corso.",
            }

        pagamento.delete()
        return {"success": True}

    @classmethod
    def impostaMetodoPredefinito(cls, idUtente: int, idMetodo: int) -> dict:
        try:
            mp = MetodoPagamento.objects.get(
                id_utente_id=idUtente, id_pagamento=idMetodo
            )
            # UC-09 Flusso 2a: Validazione idoneità metodo
            if "BLOCKED" in mp.riferimento_cifrato:
                return {
                    "success": False,
                    "errore": "Il metodo di pagamento non è idoneo o è scaduto.",
                }

            MetodoPagamento.objects.filter(id_utente_id=idUtente).update(
                is_predefinito=False
            )
            mp.is_predefinito = True
            mp.save()
            return {"success": True}
        except MetodoPagamento.DoesNotExist:
            return {"success": False, "errore": "Metodo di pagamento non trovato."}

    @classmethod
    def addebitaCorsa(cls, idUtente: int, importo: float) -> bool:
        # Simulazione interazione con API di pagamento
        return True

    @classmethod
    def calcolaCostoConPromozione(
        cls, importoBase: Decimal, utente: Utente, durata_min: int = 0
    ) -> tuple:
        """
        IF-UT.14: Calcola il costo finale applicando la migliore promozione
        attiva associata all'utente.
        Ritorna (importo_finale, nome_promozione) o (importoBase, None).
        """
        # Cerca promozioni attive non ancora utilizzate dall'utente
        campagne_attive = CampagnaPromozionale.objects.filter(
            data_scadenza__gte=timezone.now()
        )

        miglior_sconto = Decimal("0")
        miglior_promo = None

        for campagna in campagne_attive:
            # Verifica che l'utente non abbia già usato tutti gli utilizzi disponibili
            codici = CodicePromozionale.objects.filter(id_campagna=campagna)
            for codice in codici:
                # Controlla max utilizzi totali
                utilizzi_totali = UtilizzoPromozione.objects.filter(
                    id_codice=codice
                ).count()
                if (
                    codice.max_utilizzi_tot
                    and utilizzi_totali >= codice.max_utilizzi_tot
                ):
                    continue

                # Controlla se l'utente ha già usato questo codice
                gia_usato = UtilizzoPromozione.objects.filter(
                    id_utente=utente, id_codice=codice
                ).exists()
                if gia_usato:
                    continue

                # Calcola lo sconto in base al tipo
                sconto = Decimal("0")
                if campagna.tipo_sconto == CampagnaPromozionale.TipoSconto.PERCENTUALE:
                    sconto = importoBase * campagna.valore_sconto / Decimal("100")
                elif (
                    campagna.tipo_sconto
                    == CampagnaPromozionale.TipoSconto.IMPORTO_FISSO
                ):
                    sconto = min(campagna.valore_sconto, importoBase)
                elif (
                    campagna.tipo_sconto
                    == CampagnaPromozionale.TipoSconto.MINUTI_GRATIS
                ):
                    if durata_min > 0:
                        tariffa_min = importoBase / Decimal(str(durata_min))
                        minuti_gratis = min(int(campagna.valore_sconto), durata_min)
                        sconto = tariffa_min * Decimal(str(minuti_gratis))

                if sconto > miglior_sconto:
                    miglior_sconto = sconto
                    miglior_promo = campagna.nome

        importo_finale = max(Decimal("0"), importoBase - miglior_sconto)
        return (importo_finale, miglior_promo)


class GestSegnalazione:
    """Controller per gestire i guasti e il servizio di assistenza clienti."""

    @classmethod
    def registraSegnalazione(
        cls, mezzo: Mezzo, utente: Utente, tipoProblema: str
    ) -> dict:
        try:
            SegnalazioneGuasto.objects.create(
                id_utente=utente,
                id_mezzo=mezzo,
                stato_segnalazione=SegnalazioneGuasto.StatoSegnalazione.APERTA,
                tipo_problema=tipoProblema,
            )

            riepilogo = None
            corsa_terminata = False

            # Se c'è una corsa attiva su questo mezzo, terminala
            corsa = Corsa.objects.filter(
                id_utente=utente, id_mezzo=mezzo, stato_corsa=Corsa.StatoCorsa.IN_CORSO
            ).first()
            if corsa:
                riepilogo = GestCorsa.terminaCorsa(
                    corsa,
                    {"lat": float(mezzo.latitudine), "lon": float(mezzo.longitudine)},
                    forza_chiusura=True,
                )
                corsa_terminata = True

            # Un mezzo segnalato guasto diventa da revisionare (non disponibile)
            # Viene fatto ALLA FINE per evitare che GestCorsa.terminaCorsa lo reimposti su DISPONIBILE
            mezzo.stato_mezzo = Mezzo.StatoMezzo.DA_REVISIONARE
            mezzo.save()

            if corsa_terminata:
                return {
                    "success": True,
                    "corsa_terminata": True,
                    "riepilogo": riepilogo,
                }
            return {"success": True, "corsa_terminata": False}
        except Exception as e:
            return {"success": False, "errore": str(e)}

    @classmethod
    def avviaRichiestaAssistenza(cls, utente: Utente, categoria: str) -> dict:
        try:
            # UC-11 Flusso 2: Verifica disponibilità in tempo reale
            # Simuliamo la disponibilità dell'operatore basandoci sulla categoria per testing
            if categoria.lower() == "commerciale":
                return {
                    "success": True,
                    "chat_diretta": True,
                    "messaggio": "Operatore connesso. Ciao, come posso aiutarti?",
                }
            else:
                # Flusso alternativo 2a: Nessun operatore disponibile, converte in ticket asincrono
                ticket = TicketAssistenza.objects.create(
                    id_utente=utente,
                    stato=TicketAssistenza.StatoTicket.APERTO,
                    categoria=categoria,
                )
                return {
                    "success": True,
                    "chat_diretta": False,
                    "id_ticket": ticket.id_ticket,
                    "messaggio": f"Nessun operatore disponibile. Ticket #{ticket.id_ticket} creato. Ti risponderemo al più presto.",
                }
        except Exception as e:
            return {"success": False, "errore": str(e)}

    @classmethod
    def assegnaOperatore(
        cls, segnalazione: SegnalazioneGuasto, idOperatore: str
    ) -> None:
        try:
            operatore = Utente.objects.get(id_utente=int(idOperatore))
            segnalazione.id_tecnico = operatore
            segnalazione.stato_segnalazione = (
                SegnalazioneGuasto.StatoSegnalazione.IN_GESTIONE
            )
            segnalazione.save()
        except Utente.DoesNotExist:
            pass

    @classmethod
    def rispondiTicket(cls, idTicket: str, messaggio: str, mittente: str) -> None:
        try:
            ticket = TicketAssistenza.objects.get(id_ticket=int(idTicket))
            MessaggioTicket.objects.create(
                id_ticket=ticket,
                mittente=mittente,
                testo=messaggio,
                timestamp=timezone.now(),
            )
        except TicketAssistenza.DoesNotExist:
            pass

    @classmethod
    def risolviGuasto(cls, idSegnalazione: int, operatore: Utente, note: str) -> bool:
        """Risolve una segnalazione di guasto e rimette il mezzo disponibile."""
        try:
            segnalazione = SegnalazioneGuasto.objects.get(
                id_segnalazione=idSegnalazione
            )
            segnalazione.stato_segnalazione = (
                SegnalazioneGuasto.StatoSegnalazione.RISOLTA
            )
            segnalazione.id_tecnico = operatore
            segnalazione.note_risoluzione = note
            segnalazione.save()
            return True
        except SegnalazioneGuasto.DoesNotExist:
            return False


class GestZonaUrbana:
    """Controller per l'amministrazione delle zone geografiche e sanzioni."""

    restrizioniAttive = 0

    @classmethod
    def inserisciRestrizioneUrbana(
        cls, coordinate: str, tipo: str, dataInizio: str, dataFine: str, **kwargs
    ) -> bool:
        try:
            ZonaUrbana.objects.create(
                nome_zona=kwargs.get("nome_zona", "Zona senza nome"),
                tipo_restrizione=tipo,
                coordinate_perim=coordinate,
                is_attiva=True,
                limite_velocita=kwargs.get("limite_velocita"),
                limite_densita=kwargs.get("limite_densita"),
                data_inizio=dataInizio if dataInizio else timezone.now(),
                data_fine=dataFine if dataFine else None,
                incentivo_offerto=kwargs.get("incentivo_offerto"),
            )
            cls.restrizioniAttive += 1
            return True
        except Exception:
            return False

    @classmethod
    def impostaLimiteVelocita(cls, idZona: str, limiteKmh: int) -> None:
        try:
            zona = ZonaUrbana.objects.get(id_zona=int(idZona))
            zona.limite_velocita = limiteKmh
            zona.save()
        except ZonaUrbana.DoesNotExist:
            pass

    @classmethod
    def impostaLimiteDensita(cls, idZona: str, limiteMezzi: int) -> None:
        try:
            zona = ZonaUrbana.objects.get(id_zona=int(idZona))
            zona.limite_densita = limiteMezzi
            zona.save()
        except ZonaUrbana.DoesNotExist:
            pass

    @classmethod
    def configuraAreaParcheggio(
        cls, idZona: str, obbligoTermineCorsa: bool, incentivo: float
    ) -> None:
        try:
            zona = ZonaUrbana.objects.get(id_zona=int(idZona))
            zona.incentivo_offerto = Decimal(str(incentivo))
            zona.save()
        except ZonaUrbana.DoesNotExist:
            pass

    @classmethod
    def monitoraPermanenzaMezzo(
        cls, mezzo: Mezzo, zona: ZonaUrbana, tempoPermanenza: int
    ) -> bool:
        """
        UC-19: Verifica se il tempo di permanenza del mezzo nella zona
        vietata supera il limite configurato. In tal caso registra
        l'infrazione e la notifica all'Amministrazione (IF-AP.05).
        Flusso alternativo 3a: uscita nei limiti → nessuna infrazione.
        """
        # Verifica se il limite temporale è configurato e superato
        limite = zona.tempo_max_permanenza
        if limite and tempoPermanenza <= limite:
            # 3a: Il mezzo è uscito nei limiti, nessuna infrazione
            return False

        # Registra l'infrazione con notifica pendente per l'amministrazione
        InfrazioneZona.objects.create(
            id_mezzo=mezzo,
            id_zona=zona,
            timestamp=timezone.now(),
            tempo_permanenza=tempoPermanenza,
            notificata=False,  # IF-AP.05: la notifica è da inviare
        )
        return True


class GestFlotta:
    """Controller per la gestione fisica e dello stato della flotta dei mezzi."""

    @classmethod
    def pianificaManutenzione(
        cls, idMezzo: int, idOperatore: str, descrizione: str, data_pianificata: str
    ) -> bool:
        """
        UC-12: Pianificare Interventi Manutenzione
        """
        from .models import InterventoManutenzione

        try:
            mezzo = Mezzo.objects.get(id_mezzo=idMezzo)
            operatore = Utente.objects.get(id_utente=int(idOperatore))

            # Crea l'intervento
            InterventoManutenzione.objects.create(
                id_mezzo=mezzo,
                id_operatore=operatore,
                descrizione=descrizione,
                data_pianificata=data_pianificata,
                stato=InterventoManutenzione.StatoIntervento.PIANIFICATO,
            )

            # Aggiorna lo stato del mezzo
            mezzo.stato_mezzo = Mezzo.StatoMezzo.IN_MANUTENZIONE
            mezzo.save()
            return True
        except Exception as e:
            print(f"Error in pianificaManutenzione: {e}")
            return False

    @classmethod
    def completaManutenzione(cls, idIntervento: int) -> bool:
        from .models import InterventoManutenzione

        try:
            intervento = InterventoManutenzione.objects.get(id_intervento=idIntervento)
            intervento.stato = InterventoManutenzione.StatoIntervento.COMPLETATO
            intervento.save()

            # Rimetti il mezzo disponibile
            mezzo = intervento.id_mezzo
            mezzo.stato_mezzo = Mezzo.StatoMezzo.DISPONIBILE
            mezzo.save()
            return True
        except Exception:
            return False

    @classmethod
    def bloccaMezzoRemoto(cls, idMezzo: int) -> bool:
        try:
            mezzo = Mezzo.objects.get(id_mezzo=idMezzo)
            mezzo.stato_mezzo = Mezzo.StatoMezzo.BLOCCATO
            mezzo.save()
            return True
        except Mezzo.DoesNotExist:
            return False

    @classmethod
    def sbloccaMezzoRemoto(cls, idMezzo: int) -> bool:
        try:
            mezzo = Mezzo.objects.get(id_mezzo=idMezzo)
            mezzo.stato_mezzo = Mezzo.StatoMezzo.DISPONIBILE
            mezzo.save()
            return True
        except Mezzo.DoesNotExist:
            return False
