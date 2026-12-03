import django
import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'verdevia.settings')
django.setup()

import json
from django.test import RequestFactory
from core.views import api_sblocca_mezzo
from core.models import Utente, Mezzo, Prenotazione, Corsa
from core.controllers import GestCorsa

u = Utente.objects.get(email='utente@gmail.com')
m = Mezzo.objects.filter(stato_mezzo='disponibile').first()

if m:
    GestCorsa.prenotaMezzo(m, u)
    m.refresh_from_db()
    print('Mezzo prenotato:', m)
    req = RequestFactory().post('/api/sblocca/', data=json.dumps({"id_mezzo": m.id_mezzo}), content_type='application/json')
    req.session = {'user_id': u.id_utente}
    resp = api_sblocca_mezzo(req)
    print(resp.content)

