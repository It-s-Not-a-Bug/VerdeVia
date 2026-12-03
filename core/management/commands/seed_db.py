from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import date, timedelta
from core.models import (
    Utente,
    Wallet,
    Mezzo,
    TicketAssistenza,
    SegnalazioneGuasto,
    ZonaUrbana,
    InfrazioneZona,
    MetodoPagamento,
    CampagnaPromozionale,
    CodicePromozionale,
    Tariffa,
)
from decimal import Decimal


class Command(BaseCommand):
    help = "Popola il database con dati fittizi per i test"

    def handle(self, *args, **kwargs):
        self.stdout.write("Avvio seeding del database...")

        # Pulisci tabelle principali
        Utente.objects.all().delete()
        Mezzo.objects.all().delete()
        ZonaUrbana.objects.all().delete()
        CampagnaPromozionale.objects.all().delete()
        Tariffa.objects.all().delete()
        MetodoPagamento.objects.all().delete()

        # 1. Creazione Utenti
        Utente.objects.create(
            nome="Admin",
            cognome="Comune",
            email="admin@verdevia.it",
            password_hash="1234",
            ruolo=Utente.Ruolo.AMMINISTRAZIONE,
            stato_account=Utente.StatoAccount.ATTIVO,
            data_nascita=date(1980, 1, 1),
        )
        Utente.objects.create(
            nome="Operatore",
            cognome="Manutenzione",
            email="op@verdevia.it",
            password_hash="1234",
            ruolo=Utente.Ruolo.OPERATORE,
            stato_account=Utente.StatoAccount.ATTIVO,
            data_nascita=date(1990, 5, 5),
        )
        utente = Utente.objects.create(
            nome="Mario",
            cognome="Rossi",
            email="utente@gmail.com",
            password_hash="1234",
            ruolo=Utente.Ruolo.UTENTE,
            stato_account=Utente.StatoAccount.ATTIVO,
            data_nascita=date(2000, 10, 10),
        )
        utente2 = Utente.objects.create(
            nome="Laura",
            cognome="Bianchi",
            email="laura@gmail.com",
            password_hash="1234",
            ruolo=Utente.Ruolo.UTENTE,
            stato_account=Utente.StatoAccount.ATTIVO,
            data_nascita=date(1995, 3, 15),
        )

        # Wallet per gli utenti
        Wallet.objects.create(
            id_utente=utente,
            saldo_credito=Decimal("50.00"),
            data_aggiornamento=timezone.now(),
        )
        Wallet.objects.create(
            id_utente=utente2,
            saldo_credito=Decimal("25.00"),
            data_aggiornamento=timezone.now(),
        )

        # 2. Metodi di pagamento
        MetodoPagamento.objects.create(
            id_utente=utente,
            tipo="carta_credito",
            riferimento_cifrato="****4523",
            is_predefinito=True,
        )
        MetodoPagamento.objects.create(
            id_utente=utente,
            tipo="portafoglio_digitale",
            riferimento_cifrato="****PayPal",
            is_predefinito=False,
        )
        MetodoPagamento.objects.create(
            id_utente=utente2,
            tipo="carta_debito",
            riferimento_cifrato="****8901",
            is_predefinito=True,
        )

        # 3. Tariffe per tipo di mezzo
        Tariffa.objects.create(
            tipologia_mezzo="monopattino",
            costo_minuto=Decimal("0.15"),
            valida_da=timezone.now() - timedelta(days=30),
        )
        Tariffa.objects.create(
            tipologia_mezzo="bicicletta_elettrica",
            costo_minuto=Decimal("0.12"),
            valida_da=timezone.now() - timedelta(days=30),
        )
        Tariffa.objects.create(
            tipologia_mezzo="scooter",
            costo_minuto=Decimal("0.25"),
            valida_da=timezone.now() - timedelta(days=30),
        )

        # 4. Creazione Mezzi (coordinate reali di Bari a distanze diverse)
        mezzi_data = [
            # Molto vicini (entro 500m)
            ("monopattino", 85, "disponibile", 41.1175, 16.8725, 1),  # ~50m
            ("bicicletta_elettrica", 42, "disponibile", 41.1185, 16.8680, 2),  # ~350m
            ("scooter", 99, "disponibile", 41.1150, 16.8750, 1),  # ~300m
            ("monopattino", 67, "disponibile", 41.1200, 16.8710, 3),  # ~330m
            ("bicicletta_elettrica", 91, "disponibile", 41.1160, 16.8690, 2),  # ~270m
            ("scooter", 55, "disponibile", 41.1190, 16.8740, 1),  # ~270m
            
            # Media distanza (500m - 1.5km)
            ("monopattino", 70, "disponibile", 41.1250, 16.8750, 2), # ~1km Nord
            ("bicicletta_elettrica", 88, "disponibile", 41.1100, 16.8600, 1), # ~1.2km Sud-Ovest
            ("scooter", 60, "disponibile", 41.1120, 16.8850, 3), # ~1.3km Est
            ("monopattino", 95, "disponibile", 41.1280, 16.8680, 1), # ~1.2km Nord-Ovest
            ("bicicletta_elettrica", 30, "disponibile", 41.1220, 16.8800, 2), # ~800m Nord-Est
            ("scooter", 45, "disponibile", 41.1140, 16.8650, 2), # ~600m Sud-Ovest
            
            # Lunga distanza (1.5km - 3km)
            ("monopattino", 100, "disponibile", 41.1350, 16.8720, 1), # ~2km Nord
            ("bicicletta_elettrica", 55, "disponibile", 41.1000, 16.8650, 3), # ~2km Sud
            ("scooter", 82, "disponibile", 41.1150, 16.8950, 2), # ~2km Est
            ("monopattino", 33, "disponibile", 41.1300, 16.8500, 2), # ~2.5km Nord-Ovest
            
            # Altri stati
            ("monopattino", 12, "da_revisionare", 41.1200, 16.8700, 4),  # Mezzo guasto
            ("scooter", 100, "in_uso", 41.1220, 16.8720, 1),  # In uso
            ("bicicletta_elettrica", 15, "disponibile", 41.1180, 16.8730, 2), # Molto scarico (sotto 20%)
            
            # UC-02 Flusso 2a: Dati parzialmente non disponibili
            ("monopattino", None, "disponibile", 41.1170, 16.8715, 2), # Livello carica mancante
            ("scooter", 80, "disponibile", 41.1195, 16.8725, None), # Livello usura mancante
            ("bicicletta_elettrica", None, "disponibile", 41.1165, 16.8705, None), # Entrambi mancanti
        ]

        for tipologia, batteria, stato, lat, lon, usura in mezzi_data:
            autonomia = Decimal(str(batteria * 0.5)) if batteria is not None else Decimal("0.00")
            Mezzo.objects.create(
                tipologia=tipologia,
                livello_carica=batteria,
                stato_mezzo=stato,
                latitudine=lat,
                longitudine=lon,
                livello_usura=usura,
                autonomia_stimata=autonomia,
            )

        # 5. Segnalazioni e Ticket
        m_guasto = Mezzo.objects.get(stato_mezzo="da_revisionare")
        SegnalazioneGuasto.objects.create(
            id_utente=utente,
            id_mezzo=m_guasto,
            tipo_problema="freni_guasti",
            stato_segnalazione="aperta",
        )
        TicketAssistenza.objects.create(
            id_utente=utente, stato="aperto", categoria="tecnico"
        )
        TicketAssistenza.objects.create(
            id_utente=utente2, stato="aperto", categoria="pagamento"
        )

        # 6. Zone Urbane (tipi allineati allo sprint)
        ZonaUrbana.objects.create(
            nome_zona="Piazza Moro - ZTL",
            tipo_restrizione="ztl",
            coordinate_perim='{"type":"Polygon","coordinates":[[[16.869,41.116],[16.870,41.116],[16.870,41.117],[16.869,41.116]]], "center": {"lat": 41.1165, "lon": 16.8695}, "radius": 0.5}',
            is_attiva=True,
            limite_densita=5,
            limite_velocita=15,
            data_inizio=timezone.now() - timedelta(days=30),
        )
        ZonaUrbana.objects.create(
            nome_zona="Via Sparano - Cantiere",
            tipo_restrizione="cantiere",
            coordinate_perim='{"type":"Polygon","coordinates":[], "center": {"lat": 41.1500, "lon": 16.8700}, "radius": 0.3}',
            is_attiva=True,
            limite_densita=0,
            data_inizio=timezone.now(),
            data_fine=timezone.now() + timedelta(days=60),
        )
        ZonaUrbana.objects.create(
            nome_zona="Stazione Centrale - Parcheggio",
            tipo_restrizione="area_parcheggio",
            coordinate_perim='{"type":"Polygon","coordinates":[], "center": {"lat": 41.1180, "lon": 16.8710}, "radius": 0.4}',
            is_attiva=True,
            limite_densita=20,
            incentivo_offerto=Decimal("0.50"),
            data_inizio=timezone.now() - timedelta(days=90),
        )

        # 7. Infrazioni di esempio
        m_in_uso = Mezzo.objects.get(stato_mezzo="in_uso")
        ztl = ZonaUrbana.objects.get(tipo_restrizione="ztl")
        InfrazioneZona.objects.create(
            id_mezzo=m_in_uso,
            id_zona=ztl,
            timestamp=timezone.now(),
            tempo_permanenza=15,
        )

        # 8. Promozioni
        campagna = CampagnaPromozionale.objects.create(
            nome="Benvenuto VerdeVia",
            tipo_sconto="percentuale",
            valore_sconto=Decimal("20.00"),
            data_scadenza=timezone.now() + timedelta(days=30),
        )
        CodicePromozionale.objects.create(
            id_campagna=campagna, codice_testo="VERDE20", max_utilizzi_tot=100
        )
        campagna2 = CampagnaPromozionale.objects.create(
            nome="Estate in Bici",
            tipo_sconto="minuti_gratis",
            valore_sconto=Decimal("5.00"),
            data_scadenza=timezone.now() + timedelta(days=60),
        )
        CodicePromozionale.objects.create(
            id_campagna=campagna2, codice_testo="ESTATE5", max_utilizzi_tot=50
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeding completato con successo!\n"
                f"  - {Utente.objects.count()} utenti\n"
                f"  - {Mezzo.objects.count()} mezzi\n"
                f"  - {ZonaUrbana.objects.count()} zone urbane\n"
                f"  - {MetodoPagamento.objects.count()} metodi di pagamento\n"
                f"  - {CampagnaPromozionale.objects.count()} campagne promozionali\n"
                f"  - {Tariffa.objects.count()} tariffe"
            )
        )
