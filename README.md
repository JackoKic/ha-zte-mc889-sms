# ZTE MC889 SMS for Home Assistant

🇵🇱 Polski · 🇬🇧 [English below](#english)

Integracja Home Assistanta do **wysyłania i odbierania SMS-ów przez router ZTE MC889**
(5G CPE), z konfiguracją w interfejsie graficznym. Działa też z nowszym firmware,
który szyfruje pola SMS (RSA + AES-GCM).

> **Autor kodu:** integrację napisał **Claude** (model AI Anthropic) na zlecenie
> i we współpracy z @JackoKic, który testował ją na własnym MC889. Kod został
> sprawdzony na lokalnej atrapie routera (`tests/`) oraz na prawdziwym urządzeniu
> właściciela repozytorium. Inne wersje firmware mogą wymagać poprawek – zgłaszaj issues.

## Funkcje

- Odbieranie SMS-ów: sensory **Ostatnia wiadomość** (numer, data, pełna treść w atrybutach)
  i **Nieprzeczytane wiadomości**, encja zdarzenia **SMS odebrany** (wyzwalacz automatyzacji)
- Wysyłanie SMS-ów: usługa `zte_mc889_sms.send_sms` oraz pola **Odbiorca SMS / Treść SMS**
  + przycisk **Wyślij SMS** do wstawienia na dashboard
- Polskie znaki i emoji (UCS-2), automatyczny wybór kodowania GSM7/UNICODE
- Przy każdej operacji: logowanie → akcja → wylogowanie, więc nie blokuje panelu WWW routera
- Konfiguracja przez GUI (adres routera + hasło), reautoryzacja po zmianie hasła
- Częstotliwość sprawdzania SMS-ów do wyboru: **1 minuta** (domyślnie), **5 minut** lub **1 godzina**
  (Ustawienia → Urządzenia i usługi → ZTE MC889 SMS → ⚙ Konfiguruj)

## Instalacja

**HACS (repozytorium niestandardowe):** HACS → menu ⋮ → *Custom repositories* →
adres `https://github.com/JackoKic/ha-zte-mc889-sms`, kategoria *Integration* → zainstaluj → restart HA.

**Ręcznie:** skopiuj `custom_components/zte_mc889_sms` do `/config/custom_components/` i zrestartuj HA.

Potem: *Ustawienia → Urządzenia i usługi → Dodaj integrację → ZTE MC889 SMS*.
Podaj adres routera (domyślnie `192.168.0.1`) i hasło do jego panelu WWW.

## Przykłady

Automatyzacja po odebraniu SMS-a:

```yaml
triggers:
  - trigger: state
    entity_id: event.zte_mc889_sms_odebrany
actions:
  - action: notify.notify
    data:
      message: >-
        SMS od {{ trigger.to_state.attributes.number }}:
        {{ trigger.to_state.attributes.message }}
```

Wysyłanie z automatyzacji:

```yaml
actions:
  - action: zte_mc889_sms.send_sms
    data:
      number: "+48123456789"
      message: "Test z Home Assistanta"
```

## Uwagi

- Router pozwala na jedną aktywną sesję – jeśli akurat jesteś zalogowany w panelu WWW,
  odczyt może chwilowo się nie udać (integracja ponowi próbę przy następnym odpytaniu).
- Opcja „oznaczaj odebrane jako przeczytane” jest domyślnie wyłączona.
- Nazwa encji zdarzenia zależy od języka HA – sprawdź ją w *Encje*.

## Podziękowania i źródła

Projekt nie zawiera cudzego kodu, ale korzysta z wiedzy o protokole routera
zebranej przez społeczność. Dziękuję autorom:

- [Kajkac/ZTE-MC-Home-assistant-repo](https://github.com/Kajkac/ZTE-MC-Home-assistant-repo) –
  opis szyfrowania pól SMS na nowszym firmware (wymiana klucza RSA, AES-GCM, format
  `iv + tag + ciphertext`) oraz zachowanie `AD` przy zapisie; to repozytorium jest na licencji GPL-3.0,
  a ten projekt napisano od nowa (inna architektura, asynchroniczny klient)
- [tpoechtrager/ZTE-Web-Script](https://github.com/tpoechtrager/ZTE-Web-Script) –
  algorytm logowania MC888/MC889 (SHA-256, `LD`, `RD`, `AD`)
- [paulo-correia/ZTE_API_and_Hack](https://github.com/paulo-correia/ZTE_API_and_Hack) i
  [mariodian – ZTE SMS Forwarder](https://gist.github.com/mariodian/bafe4b0a83226d7680ee41424c4e5b7b) –
  podstawy API `goform` (SMS, odczyt skrzynki)
- [FratteFlorian/zte-cpe-sms](https://github.com/FratteFlorian/zte-cpe-sms) – opis pułapek
  protokołu MC889 (kolejność `AD`, `order_by`, format treści)

## Licencja

[MIT](LICENSE) © 2026 JackoKic

---

## English

Home Assistant integration to **send and receive SMS through a ZTE MC889** 5G CPE router,
set up entirely from the UI. Supports newer firmware that encrypts SMS fields (RSA + AES-GCM).

> **Code authorship:** written by **Claude** (Anthropic's AI model) in collaboration with
> @JackoKic, who tested it on his own MC889. It is covered by an offline mock-router test
> (`tests/`) and verified on the owner's real device. Other firmware versions may need fixes – please open issues.

**Features:** last-message and unread sensors, an *SMS received* event entity (automation trigger),
`zte_mc889_sms.send_sms` service, and recipient/text fields plus a *Send SMS* button for dashboards.
Unicode (UCS-2) text, automatic GSM7/UNICODE selection. Each operation logs in, acts and logs out,
so the router's web panel isn't locked.

**Install:** HACS → Custom repositories → `https://github.com/JackoKic/ha-zte-mc889-sms` (Integration),
or copy `custom_components/zte_mc889_sms` into `/config/custom_components/`; restart HA;
*Settings → Devices & services → Add integration → ZTE MC889 SMS*.

**Notes:** the router allows one active session at a time; polling interval is selectable in the integration options (1 min default, 5 min, 1 h);
"mark as read" is optional and off by default.

**Credits:** protocol knowledge from the community – see the list above (Kajkac, tpoechtrager,
paulo-correia, mariodian, FratteFlorian). No third-party code is included; this is a fresh implementation.

**License:** MIT.
