# Alexa ↔ Home Assistant (Smart Home Skill auto-hébergée)

Contrôle à la voix tes appareils Home Assistant (lumières, volets Edisio,
interrupteurs, scènes…) avec **Alexa / Echo**, **gratuitement**, sans
abonnement Nabu Casa.

> « Alexa, allume la lumière du salon » · « Alexa, ouvre le volet de la cuisine »

## Comment ça marche

Une compétence (« skill ») Alexa de type **Smart Home** ne peut pas appeler
directement ton Home Assistant : ce sont les serveurs d'Amazon qui contactent
une fonction **AWS Lambda**, qui relaie ensuite les commandes vers ton HA.

```
   Ta voix ─▶ Echo ─▶ Cloud Amazon ─▶ AWS Lambda (proxy)
                                            │  HTTPS + jeton OAuth
                                            ▼
                                   Home Assistant
                                   /api/alexa/smart_home   (intégré à HA core)
```

- **Côté Home Assistant** : rien à installer (pas de HACS). Le support Alexa est
  **déjà inclus** dans HA. On l'active avec quelques lignes de configuration.
- **AWS Lambda** : un petit proxy d'une trentaine de lignes (fourni ici).
- **Amazon Developer** : création de la skill + liaison de compte (OAuth) qui
  pointe vers le serveur OAuth **natif** de Home Assistant — pas de secret à
  gérer côté HA.

> ℹ️ **Pourquoi pas un module HACS ?** Parce que la partie Home Assistant existe
> déjà nativement : un module HACS n'apporterait rien et ajouterait de la
> fragilité. Ce dépôt contient donc le code Lambda, la configuration prête à
> coller et ce guide.

---

## Prérequis

- [x] **Home Assistant accessible en HTTPS public** avec un **certificat valide**
  (Let's Encrypt / DuckDNS). Les certificats **auto-signés sont refusés** par
  Amazon. Exemple : `https://maison.duckdns.org`.
- [x] Un **compte Amazon** (le même que ton app Alexa).
- [x] Un **compte AWS** (gratuit — cette Lambda reste dans le *free tier*).
- [x] Un **Echo** ou l'app Alexa configurée en **français**.

> Si HA est derrière un reverse proxy (Nginx, Traefik, add-on Nginx…), assure-toi
> que la section `http:` autorise le proxy :
> ```yaml
> http:
>   use_x_forwarded_for: true
>   trusted_proxies:
>     - 172.30.33.0/24   # adapte à ton réseau / proxy
> ```

---

## Étape 1 — Activer Alexa dans Home Assistant

1. Copie le contenu de [`homeassistant/configuration_alexa.yaml`](homeassistant/configuration_alexa.yaml)
   dans ton `configuration.yaml` (ou inclus-le).
2. Adapte la liste des domaines / entités exposées, et les `entity_config` des
   volets (mets tes vrais `entity_id`, visibles dans **Outils de développement ▸
   États**).
3. **Outils de développement ▸ YAML ▸ Vérifier la configuration**, puis
   **redémarre Home Assistant**.

À ce stade, l'endpoint `https://TON-HA/api/alexa/smart_home` est actif (il
répond `401` si on l'appelle sans jeton — c'est normal).

---

## Étape 2 — Créer la skill Smart Home (console développeur Amazon)

1. Va sur <https://developer.amazon.com/alexa/console/ask> et connecte-toi avec
   **ton compte Amazon** (celui de l'app Alexa).
2. **Create Skill**.
   - **Skill name** : `Maison` (ce que tu veux).
   - **Primary locale** : **Français (FR)**.
   - **Type** : **Smart Home**.
   - **Hosting** : *Provision your own*.
3. Clique **Create skill**.
4. Sur la page de la skill, **copie le « Skill ID »** (de la forme
   `amzn1.ask.skill.xxxxxxxx`). Tu en auras besoin à l'étape 3.

Laisse cet onglet ouvert, on y revient à l'étape 4.

---

## Étape 3 — Créer la fonction AWS Lambda

> ⚠️ **Région importante** : pour une skill **en français / Europe**, la Lambda
> doit être dans la région **Europe (Irlande) `eu-west-1`**. Sélectionne-la en
> haut à droite de la console AWS **avant** de créer la fonction.

1. Console AWS ▸ **Lambda** ▸ **Create function**.
   - **Author from scratch**.
   - **Function name** : `HomeAssistant-Alexa`.
   - **Runtime** : **Python 3.12** (ou version proposée la plus récente).
   - **Create function**.
2. Onglet **Code** : remplace le contenu de `lambda_function.py` par celui de
   [`lambda/lambda_function.py`](lambda/lambda_function.py), puis **Deploy**.
3. Onglet **Configuration ▸ Environment variables** ▸ **Edit ▸ Add** :
   - **Key** : `BASE_URL`
   - **Value** : l'URL HTTPS de ton HA, **sans / final** —
     ex. `https://maison.duckdns.org`
   - *(Optionnel, debug)* `DEBUG` = `True`
   - **Save**.
4. En haut, onglet **Function overview** ▸ **Add trigger** :
   - Choisis **Alexa Smart Home**.
   - **Application ID** : colle le **Skill ID** de l'étape 2.
   - **Add**.
5. **Copie l'ARN** de la fonction (coin haut droit, de la forme
   `arn:aws:lambda:eu-west-1:123456789:function:HomeAssistant-Alexa`).

---

## Étape 4 — Relier la skill à la Lambda

1. Retourne dans la console développeur Amazon (onglet de l'étape 2).
2. Section **Smart Home** ▸ **Default endpoint** :
   - Colle l'**ARN de la Lambda** dans le champ **Europe**.
   - **Save**.

---

## Étape 5 — Liaison de compte (Account Linking → OAuth Home Assistant)

C'est ici que se fait l'**identification** : Alexa se connectera à **ton** Home
Assistant avec **ton** compte HA. Home Assistant joue le rôle de serveur OAuth ;
aucun secret n'est à créer côté HA.

Dans la skill ▸ **Account Linking** :

| Champ | Valeur |
|---|---|
| **Do you allow users to link...** | **Oui / Activé** |
| **Security Provider Information** | **Auth Code Grant** |
| **Authorization URI** | `https://TON-HA/auth/authorize` |
| **Access Token URI** | `https://TON-HA/auth/token` |
| **Client ID** | `https://layla.amazon.com/` *(Europe — voir note ci-dessous)* |
| **Client Secret** | n'importe quoi, ex. `ignore-me` *(HA ne le vérifie pas)* |
| **Client Authentication Scheme** | **Credentials in request body** |
| **Scope** | ajoute `smart_home` |
| **Domain List** | `TON-HA` (le domaine seul, ex. `maison.duckdns.org`) |

Remplace `TON-HA` par ton domaine, ex. `maison.duckdns.org`.

> 🌍 **Le Client ID dépend de ta région Amazon** (il doit correspondre au domaine
> des URL de redirection imposées par Amazon) :
> - **Europe / Inde** : `https://layla.amazon.com/`
> - **Amérique du Nord** : `https://pitangui.amazon.com/`
> - **Extrême-Orient (Japon)** : `https://alexa.amazon.co.jp/`
>
> En France, utilise **`https://layla.amazon.com/`**.

**Save**. Amazon affiche en bas des **« Redirect URLs »** : elles sont
automatiquement autorisées par HA car sur le même domaine que le Client ID, tu
n'as donc rien à faire de plus côté Home Assistant.

---

## Étape 6 — Activer la skill et découvrir les appareils

1. Ouvre l'**app Alexa** (mobile) ▸ **Plus ▸ Skills et jeux ▸ Vos skills ▸
   onglet « Dev »** (ou « En développement »).
2. Ouvre ta skill ▸ **Activer pour utilisation**.
3. Une page de connexion **Home Assistant** s'ouvre : connecte-toi avec ton
   compte HA et **autorise**.
4. Alexa propose de **découvrir les appareils** → accepte, ou dis
   **« Alexa, découvre mes appareils »**.

Tes entités Edisio (lumières, volets, interrupteurs…) apparaissent dans
**Appareils**.

---

## Étape 7 — Tester à la voix 🎉

- « Alexa, **allume** la lumière du salon »
- « Alexa, **mets** la lumière du salon **à 40 %** » *(si variateur)*
- « Alexa, **ouvre** / **ferme** le volet de la cuisine »
- « Alexa, **active** la scène cinéma »

---

## Dépannage

| Symptôme | Piste |
|---|---|
| Aucun appareil trouvé | Vérifie le bloc `alexa:` + redémarrage HA. Teste `https://TON-HA/api/alexa/smart_home` → doit répondre **401** (pas 404). |
| « Impossible de lier le compte » | Vérifie les URL `/auth/authorize` et `/auth/token`, le **Client ID** selon ta région, et que HA est joignable de l'extérieur en HTTPS **valide**. |
| Erreur 401/403 dans Alexa | Re-lie le compte (désactiver puis réactiver la skill). Le certificat doit être **valide** (pas auto-signé). |
| Volet reconnu mais « ouvrir » ne marche pas | Ajoute `display_categories: INTERIOR_BLIND` (voir `configuration_alexa.yaml`) ou `device_class: shade` (voir `customize_edisio.yaml`). |
| Rien ne se passe | **Logs Lambda** : AWS ▸ Lambda ▸ onglet **Monitor ▸ View CloudWatch logs**. Mets `DEBUG=True`. Côté HA : journaux du composant `alexa`. |
| Reverse proxy | Configure `http: use_x_forwarded_for + trusted_proxies` (voir Prérequis). |

---

## Aller plus loin (optionnel)

**Remontée d'état proactive** — pour qu'Alexa connaisse l'état réel des appareils
(et le pousse sans interroger), il faut activer *proactive state reporting* :
créer un profil **« Login with Amazon »**, récupérer `client_id` / `client_secret`,
puis décommenter `endpoint` / `client_id` / `client_secret` dans
`configuration_alexa.yaml`. Non nécessaire pour piloter à la voix.

**Filtrer finement** — utilise `include_entities` / `exclude_entities` dans le
bloc `filter:` pour ne partager que ce que tu veux.

---

## Licence

MIT — © sdavid66
