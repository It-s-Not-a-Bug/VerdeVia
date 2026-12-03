"""
VerdeVia — Modelli Django (Layer Model)
=======================================
18 tabelle definite in conformità alla sezione 2.5 del documento Sprint Finale,
con le incongruenze ENUM risolte e approvate.

Ogni modello corrisponde a una tabella della struttura fisica del database.
I nomi delle tabelle (db_table) seguono la convenzione del PDF in UPPER_SNAKE_CASE.
"""

from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator


# =============================================================================
# 1. UTENTE
# =============================================================================
class Utente(models.Model):
    """Account registrato nel sistema (utente finale, operatore, amministrazione)."""

    class Ruolo(models.TextChoices):
        UTENTE = "utente", "Utente"
        OPERATORE = "operatore", "Operatore"
        AMMINISTRAZIONE = "amministrazione", "Amministrazione"

    class StatoAccount(models.TextChoices):
        ATTIVO = "attivo", "Attivo"
        SOSPESO = "sospeso", "Sospeso"
        BLOCCATO = "bloccato", "Bloccato"

    id_utente = models.AutoField(primary_key=True)
    nome = models.CharField(max_length=100)
    cognome = models.CharField(max_length=100)
    email = models.CharField(max_length=150, unique=True)
    password_hash = models.CharField(max_length=255)
    ruolo = models.CharField(max_length=20, choices=Ruolo.choices)
    stato_account = models.CharField(
        max_length=20,
        choices=StatoAccount.choices,
        null=True,
        blank=True,
    )
    data_nascita = models.DateField()

    class Meta:
        db_table = "UTENTE"

    def __str__(self):
        return f"{self.nome} {self.cognome} ({self.ruolo})"


# =============================================================================
# 2. WALLET
# =============================================================================
class Wallet(models.Model):
    """Portafoglio crediti/bonus dell'utente. Relazione 1:1 con UTENTE."""

    id_wallet = models.AutoField(primary_key=True)
    id_utente = models.OneToOneField(
        Utente,
        on_delete=models.CASCADE,
        db_column="id_utente",
    )
    saldo_credito = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
    )
    data_aggiornamento = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "WALLET"

    def __str__(self):
        return f"Wallet di {self.id_utente} — saldo: {self.saldo_credito}"


# =============================================================================
# 3. METODO_PAGAMENTO
# =============================================================================
class MetodoPagamento(models.Model):
    """Strumento di pagamento associato al profilo di un utente."""

    class TipoPagamento(models.TextChoices):
        CARTA_CREDITO = "carta_credito", "Carta di credito"
        CARTA_DEBITO = "carta_debito", "Carta di debito"
        PORTAFOGLIO_DIGITALE = "portafoglio_digitale", "Portafoglio digitale"

    id_pagamento = models.AutoField(primary_key=True)
    id_utente = models.ForeignKey(
        Utente,
        on_delete=models.CASCADE,
        db_column="id_utente",
    )
    tipo = models.CharField(max_length=30, choices=TipoPagamento.choices)
    riferimento_cifrato = models.CharField(max_length=255)
    is_predefinito = models.BooleanField(null=True, blank=True)

    class Meta:
        db_table = "METODO_PAGAMENTO"

    def __str__(self):
        return f"{self.tipo} — {'predefinito' if self.is_predefinito else 'secondario'}"


# =============================================================================
# 4. LOG_DISCIPLINARE
# =============================================================================
class LogDisciplinare(models.Model):
    """
    Registro immutabile delle azioni disciplinari.
    Tabella append-only: non sono ammesse operazioni di UPDATE o DELETE.
    """

    class TipoAzione(models.TextChoices):
        AVVISO = "avviso", "Avviso"
        SOSPENSIONE = "sospensione", "Sospensione"
        BLOCCO_ACCOUNT = "blocco_account", "Blocco account"
        RIABILITAZIONE = "riabilitazione", "Riabilitazione"

    id_log = models.AutoField(primary_key=True)
    id_utente = models.ForeignKey(
        Utente,
        on_delete=models.CASCADE,
        related_name="log_disciplinari_ricevuti",
        db_column="id_utente",
    )
    id_operatore = models.ForeignKey(
        Utente,
        on_delete=models.CASCADE,
        related_name="log_disciplinari_emessi",
        db_column="id_operatore",
    )
    tipo_azione = models.CharField(max_length=20, choices=TipoAzione.choices)
    motivazione = models.CharField(max_length=255)
    durata_giorni = models.IntegerField(null=True, blank=True)
    timestamp_azione = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "LOG_DISCIPLINARE"

    def __str__(self):
        return f"{self.tipo_azione} su {self.id_utente} — {self.motivazione}"


# =============================================================================
# 5. MEZZO
# =============================================================================
class Mezzo(models.Model):
    """Veicolo della flotta condivisa."""

    class Tipologia(models.TextChoices):
        MONOPATTINO = "monopattino", "Monopattino"
        BICICLETTA_ELETTRICA = "bicicletta_elettrica", "Bicicletta elettrica"
        SCOOTER = "scooter", "Scooter"

    class StatoMezzo(models.TextChoices):
        DISPONIBILE = "disponibile", "Disponibile"
        PRENOTATO = "prenotato", "Prenotato"
        IN_USO = "in_uso", "In uso"
        NON_DISPONIBILE = "non_disponibile", "Non disponibile"
        BLOCCATO = "bloccato", "Bloccato"
        DA_REVISIONARE = "da_revisionare", "Da revisionare"
        IN_MANUTENZIONE = "in_manutenzione", "In manutenzione"

    id_mezzo = models.AutoField(primary_key=True)
    tipologia = models.CharField(max_length=25, choices=Tipologia.choices)
    stato_mezzo = models.CharField(
        max_length=20,
        choices=StatoMezzo.choices,
        null=True,
        blank=True,
    )
    livello_carica = models.SmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    autonomia_stimata = models.DecimalField(max_digits=6, decimal_places=2)
    livello_usura = models.SmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    latitudine = models.DecimalField(max_digits=9, decimal_places=6)
    longitudine = models.DecimalField(max_digits=9, decimal_places=6)

    class Meta:
        db_table = "MEZZO"

    def __str__(self):
        return f"{self.tipologia} #{self.id_mezzo} — {self.stato_mezzo}"


# =============================================================================
# 6. TARIFFA
# =============================================================================
class Tariffa(models.Model):
    """Costo al minuto per tipologia di mezzo, con validità temporale."""

    id_tariffa = models.AutoField(primary_key=True)
    tipologia_mezzo = models.CharField(
        max_length=25,
        choices=Mezzo.Tipologia.choices,
    )
    costo_minuto = models.DecimalField(max_digits=6, decimal_places=4)
    valida_da = models.DateTimeField()
    valida_a = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "TARIFFA"

    def __str__(self):
        return f"{self.tipologia_mezzo} — €{self.costo_minuto}/min"


# =============================================================================
# 7. PRENOTAZIONE
# =============================================================================
class Prenotazione(models.Model):
    """Riserva esclusiva di un mezzo da parte di un utente."""

    class StatoPrenotazione(models.TextChoices):
        ATTIVA = "attiva", "Attiva"
        SCADUTA = "scaduta", "Scaduta"
        UTILIZZATA = "utilizzata", "Utilizzata"
        ANNULLATA = "annullata", "Annullata"

    id_prenotazione = models.AutoField(primary_key=True)
    id_utente = models.ForeignKey(
        Utente,
        on_delete=models.CASCADE,
        db_column="id_utente",
    )
    id_mezzo = models.ForeignKey(
        Mezzo,
        on_delete=models.CASCADE,
        db_column="id_mezzo",
    )
    timestamp_creazione = models.DateTimeField(null=True, blank=True)
    timestamp_scadenza = models.DateTimeField()
    stato = models.CharField(
        max_length=15,
        choices=StatoPrenotazione.choices,
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "PRENOTAZIONE"

    def __str__(self):
        return f"Prenotazione #{self.id_prenotazione} — {self.stato}"


# =============================================================================
# 8. CORSA
# =============================================================================
class Corsa(models.Model):
    """Sessione di noleggio di un mezzo da parte di un utente."""

    class StatoCorsa(models.TextChoices):
        PRENOTATA = "prenotata", "Prenotata"
        IN_CORSO = "in_corso", "In corso"
        IN_PAUSA = "in_pausa", "In pausa"
        TERMINATA = "terminata", "Terminata"
        ANNULLATA = "annullata", "Annullata"

    id_corsa = models.AutoField(primary_key=True)
    id_utente = models.ForeignKey(
        Utente,
        on_delete=models.CASCADE,
        db_column="id_utente",
    )
    id_mezzo = models.ForeignKey(
        Mezzo,
        on_delete=models.CASCADE,
        db_column="id_mezzo",
    )
    id_pagamento = models.ForeignKey(
        MetodoPagamento,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_pagamento",
    )
    id_prenotazione = models.OneToOneField(
        Prenotazione,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_prenotazione",
    )
    tariffa_applicata = models.DecimalField(max_digits=6, decimal_places=4)
    inizio_corsa = models.DateTimeField()
    fine_corsa = models.DateTimeField(null=True, blank=True)
    stato_corsa = models.CharField(max_length=15, choices=StatoCorsa.choices)
    importo_totale = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "CORSA"

    def __str__(self):
        return f"Corsa #{self.id_corsa} — {self.stato_corsa}"


# =============================================================================
# 9. SOSTA_TEMPORANEA
# =============================================================================
class SostaTemporanea(models.Model):
    """Pausa intermedia durante una corsa attiva."""

    id_sosta = models.AutoField(primary_key=True)
    id_corsa = models.ForeignKey(
        Corsa,
        on_delete=models.CASCADE,
        db_column="id_corsa",
    )
    inizio_sosta = models.DateTimeField()
    fine_sosta = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "SOSTA_TEMPORANEA"

    def __str__(self):
        return f"Sosta nella corsa #{self.id_corsa_id}"


# =============================================================================
# 10. TRACCIA_GPS
# =============================================================================
class TracciaGps(models.Model):
    """Punto di rilevamento spaziale durante una corsa."""

    id_traccia = models.AutoField(primary_key=True)
    id_corsa = models.ForeignKey(
        Corsa,
        on_delete=models.CASCADE,
        db_column="id_corsa",
    )
    latitudine = models.DecimalField(max_digits=9, decimal_places=6)
    longitudine = models.DecimalField(max_digits=9, decimal_places=6)
    ordinamento = models.IntegerField(null=True, blank=True)
    timestamp = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "TRACCIA_GPS"

    def __str__(self):
        return f"GPS #{self.id_traccia} — corsa #{self.id_corsa_id}"


# =============================================================================
# 11. CAMPAGNA_PROMOZIONALE
# =============================================================================
class CampagnaPromozionale(models.Model):
    """Campagna sconto con tipo e valore."""

    class TipoSconto(models.TextChoices):
        PERCENTUALE = "percentuale", "Percentuale"
        IMPORTO_FISSO = "importo_fisso", "Importo fisso"
        MINUTI_GRATIS = "minuti_gratis", "Minuti gratis"

    id_campagna = models.AutoField(primary_key=True)
    nome = models.CharField(max_length=100)
    tipo_sconto = models.CharField(max_length=20, choices=TipoSconto.choices)
    valore_sconto = models.DecimalField(max_digits=6, decimal_places=2)
    data_scadenza = models.DateTimeField()

    class Meta:
        db_table = "CAMPAGNA_PROMOZIONALE"

    def __str__(self):
        return f"{self.nome} — {self.tipo_sconto} {self.valore_sconto}"


# =============================================================================
# 12. CODICE_PROMOZIONALE
# =============================================================================
class CodicePromozionale(models.Model):
    """Codice univoco associato a una campagna promozionale."""

    id_codice = models.AutoField(primary_key=True)
    id_campagna = models.ForeignKey(
        CampagnaPromozionale,
        on_delete=models.CASCADE,
        db_column="id_campagna",
    )
    codice_testo = models.CharField(max_length=20, unique=True)
    max_utilizzi_tot = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "CODICE_PROMOZIONALE"

    def __str__(self):
        return f"Codice: {self.codice_testo}"


# =============================================================================
# 13. UTILIZZO_PROMOZIONE
# =============================================================================
class UtilizzoPromozione(models.Model):
    """Entità transazionale N:M tra Utente e Codice Promozionale."""

    id_utilizzo = models.AutoField(primary_key=True)
    id_utente = models.ForeignKey(
        Utente,
        on_delete=models.CASCADE,
        db_column="id_utente",
    )
    id_codice = models.ForeignKey(
        CodicePromozionale,
        on_delete=models.CASCADE,
        db_column="id_codice",
    )
    id_corsa = models.ForeignKey(
        Corsa,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_corsa",
    )

    class Meta:
        db_table = "UTILIZZO_PROMOZIONE"

    def __str__(self):
        return f"Utilizzo #{self.id_utilizzo} — utente {self.id_utente_id}"


# =============================================================================
# 14. TICKET_ASSISTENZA
# =============================================================================
class TicketAssistenza(models.Model):
    """Richiesta di assistenza / sessione chat con il servizio clienti."""

    class StatoTicket(models.TextChoices):
        APERTO = "aperto", "Aperto"
        IN_LAVORAZIONE = "in_lavorazione", "In lavorazione"
        CHIUSO = "chiuso", "Chiuso"

    class CategoriaTicket(models.TextChoices):
        TECNICO = "tecnico", "Tecnico"
        PAGAMENTO = "pagamento", "Pagamento"
        ACCOUNT = "account", "Account"
        ALTRO = "altro", "Altro"

    id_ticket = models.AutoField(primary_key=True)
    id_utente = models.ForeignKey(
        Utente,
        on_delete=models.CASCADE,
        related_name="ticket_aperti",
        db_column="id_utente",
    )
    id_operatore = models.ForeignKey(
        Utente,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ticket_assegnati",
        db_column="id_operatore",
    )
    stato = models.CharField(
        max_length=20,
        choices=StatoTicket.choices,
        null=True,
        blank=True,
    )
    categoria = models.CharField(max_length=15, choices=CategoriaTicket.choices)

    class Meta:
        db_table = "TICKET_ASSISTENZA"

    def __str__(self):
        return f"Ticket #{self.id_ticket} — {self.categoria} ({self.stato})"


# =============================================================================
# 15. MESSAGGIO_TICKET
# =============================================================================
class MessaggioTicket(models.Model):
    """Singolo messaggio in un ticket di assistenza."""

    class Mittente(models.TextChoices):
        UTENTE = "utente", "Utente"
        OPERATORE = "operatore", "Operatore"

    id_messaggio = models.AutoField(primary_key=True)
    id_ticket = models.ForeignKey(
        TicketAssistenza,
        on_delete=models.CASCADE,
        db_column="id_ticket",
    )
    mittente = models.CharField(max_length=15, choices=Mittente.choices)
    testo = models.TextField()
    ordinamento = models.IntegerField(null=True, blank=True)
    timestamp = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "MESSAGGIO_TICKET"

    def __str__(self):
        return f"Messaggio #{self.id_messaggio} — {self.mittente}"


# =============================================================================
# 16. SEGNALAZIONE_GUASTO
# =============================================================================
class SegnalazioneGuasto(models.Model):
    """Segnalazione di malfunzionamento di un mezzo della flotta."""

    class StatoSegnalazione(models.TextChoices):
        APERTA = "aperta", "Aperta"
        IN_GESTIONE = "in_gestione", "In gestione"
        RISOLTA = "risolta", "Risolta"

    id_segnalazione = models.AutoField(primary_key=True)
    id_utente = models.ForeignKey(
        Utente,
        on_delete=models.CASCADE,
        related_name="segnalazioni_inviate",
        db_column="id_utente",
    )
    id_mezzo = models.ForeignKey(
        Mezzo,
        on_delete=models.CASCADE,
        db_column="id_mezzo",
    )
    id_tecnico = models.ForeignKey(
        Utente,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="segnalazioni_assegnate",
        db_column="id_tecnico",
    )
    stato_segnalazione = models.CharField(
        max_length=15,
        choices=StatoSegnalazione.choices,
        null=True,
        blank=True,
    )
    tipo_problema = models.CharField(max_length=100)
    note_risoluzione = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "SEGNALAZIONE_GUASTO"

    def __str__(self):
        return f"Segnalazione #{self.id_segnalazione} — {self.stato_segnalazione}"


# =============================================================================
# 17. ZONA_URBANA
# =============================================================================
class ZonaUrbana(models.Model):
    """Area geografica soggetta a restrizioni di viabilità."""

    class TipoRestrizione(models.TextChoices):
        ZTL = "ztl", "ZTL"
        CANTIERE = "cantiere", "Cantiere"
        ZONA_SENSIBILE = "zona_sensibile", "Zona sensibile"
        AREA_PARCHEGGIO = "area_parcheggio", "Area di parcheggio"

    id_zona = models.AutoField(primary_key=True)
    nome_zona = models.CharField(max_length=100, default="Zona senza nome")
    tipo_restrizione = models.CharField(
        max_length=20,
        choices=TipoRestrizione.choices,
    )
    coordinate_perim = models.TextField()
    is_attiva = models.BooleanField(default=True)
    limite_velocita = models.IntegerField(null=True, blank=True)
    limite_densita = models.IntegerField(null=True, blank=True)
    data_inizio = models.DateTimeField(null=True, blank=True)
    data_fine = models.DateTimeField(null=True, blank=True)
    obbligo_termine_corsa = models.BooleanField(default=False)
    tempo_max_permanenza = models.IntegerField(
        null=True,
        blank=True,
        help_text="Tempo massimo di permanenza in minuti prima di generare infrazione",
    )
    incentivo_offerto = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )

    class Meta:
        db_table = "ZONA_URBANA"

    def __str__(self):
        return f"Zona #{self.id_zona} — {self.nome_zona} ({self.tipo_restrizione})"


# =============================================================================
# 18. INFRAZIONE_ZONA
# =============================================================================
class InfrazioneZona(models.Model):
    """Infrazione per permanenza di un mezzo in zona vietata."""

    id_infrazione = models.AutoField(primary_key=True)
    id_mezzo = models.ForeignKey(
        Mezzo,
        on_delete=models.CASCADE,
        db_column="id_mezzo",
    )
    id_zona = models.ForeignKey(
        ZonaUrbana,
        on_delete=models.CASCADE,
        db_column="id_zona",
    )
    timestamp = models.DateTimeField()
    tempo_permanenza = models.IntegerField(null=True, blank=True)
    notificata = models.BooleanField(default=False)

    class Meta:
        db_table = "INFRAZIONE_ZONA"

    def __str__(self):
        return f"Infrazione #{self.id_infrazione} — mezzo #{self.id_mezzo_id}"


class InterventoManutenzione(models.Model):
    """
    UC-12: Rappresenta un intervento di manutenzione pianificato per un mezzo.
    """

    class StatoIntervento(models.TextChoices):
        PIANIFICATO = "pianificato", "Pianificato"
        COMPLETATO = "completato", "Completato"

    id_intervento = models.AutoField(primary_key=True)
    id_mezzo = models.ForeignKey(Mezzo, on_delete=models.CASCADE, db_column="id_mezzo")
    id_operatore = models.ForeignKey(
        Utente, on_delete=models.SET_NULL, null=True, db_column="id_operatore"
    )
    descrizione = models.TextField()
    data_pianificata = models.DateTimeField()
    stato = models.CharField(
        max_length=20,
        choices=StatoIntervento.choices,
        default=StatoIntervento.PIANIFICATO,
    )
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "intervento_manutenzione"
