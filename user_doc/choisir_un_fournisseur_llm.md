# Choisir un fournisseur conforme pour l'assistant

L'assistant de Skolastix (module `llm_base`) répond aux questions en s'appuyant sur un **modèle de
langage**, hébergé par un fournisseur extérieur. Cette page explique pourquoi ce fournisseur ne se
choisit pas à la légère, quel fournisseur Skolastix recommande, et ce qu'il faut vérifier avant d'en
retenir un autre. Elle s'adresse à l'administrateur de la base, qui renseigne les paramètres de
l'assistant, et au délégué à la protection des données de l'établissement.

Pour la mise en service pas à pas, voir le [guide du chef d'établissement](chef_etablissement_doc.md),
§13 « L'assistant ».

## 1. Ce que le fournisseur reçoit

Pour répondre, l'assistant envoie au modèle la question posée **et les données nécessaires à la
réponse**, lues avec les droits de l'utilisateur : noms d'élèves, de responsables et de personnels,
classes, services, emplois du temps. Le modèle reçoit donc des **données personnelles**, dont celles
d'élèves mineurs.

Skolastix limite ce qui part : seuls les champs utiles à la question sont transmis, les données
personnelles sont écartées des champs envoyés par défaut, et le serveur Skolastix ne conserve aucun
contenu des échanges (seulement des informations techniques : date, nombre de jetons, durée). Mais ce
qui est envoyé au fournisseur, lui, est traité chez lui.

C'est pourquoi le choix du fournisseur relève de l'établissement et de son délégué à la protection
des données, et non d'un simple réglage technique.

## 2. Les exigences

Un fournisseur convient s'il remplit **toutes** les conditions suivantes :

1. **Hébergement qualifié SecNumCloud**, en France ou dans l'Union européenne, sans soumission à une
   législation extra-européenne qui permettrait d'accéder aux données.
2. **Aucune conservation des contenus** : ni les questions ni les réponses ne sont stockées, ni
   réutilisées pour entraîner des modèles. Seules des métadonnées techniques peuvent l'être.
3. **Un cadre contractuel RGPD** : le fournisseur agit comme sous-traitant (article 28 du RGPD), et
   ce traitement est inscrit au registre de l'établissement.
4. **Compatibilité technique** : une API compatible OpenAI (`/v1/chat/completions`, clé passée en
   jeton Bearer) et un modèle qui sait **appeler des outils** (*function calling*). Sans cela,
   l'assistant ne peut pas lire les données de la base.

## 3. Le fournisseur recommandé : Albert (DINUM)

**Albert** est la plateforme de modèles de langage de l'État, opérée par la DINUM. C'est le
fournisseur par défaut de Skolastix, et le seul pris en charge pour l'instant :

- hébergement sur des infrastructures publiques qualifiées SecNumCloud ;
- aucune conservation des questions ni des réponses ; la DINUM agit comme sous-traitant au sens de
  l'article 28 du RGPD ;
- API compatible OpenAI, modèles à poids ouverts qui savent appeler des outils.

**Obtenir une clé.** Les agents publics se connectent au site d'Albert avec leur compte
**ProConnect** et créent une clé dans la rubrique des clés d'API. La clé n'est affichée qu'une fois :
notez-la. Chaque base utilise sa propre clé, ce qui répartit les quotas d'Albert entre
établissements.

**Paramètres de la base** (Paramètres › Config globale, rubrique **[Assistant]**) :

| Paramètre | Valeur pour Albert |
|---|---|
| Adresse du fournisseur | `https://albert.api.etalab.gouv.fr/v1` (préremplie) |
| Clé d'accès | la clé créée sur le site d'Albert |
| Modèle | `openweight-large` (prérempli) |

Pour changer de fournisseur, modifiez d'abord l'adresse, puis saisissez la clé : changer
l'adresse efface la clé déjà enregistrée. C'est une protection : sans elle, quelqu'un qui peut
modifier les paramètres pourrait faire envoyer votre clé à un autre serveur que celui du
fournisseur.

Un nom de modèle de la forme `openweight-…` est un alias stable : il continue de fonctionner quand la
DINUM remplace le modèle qu'il désigne.

**Limites connues.** Albert est réservé aux agents de l'État et aux organismes sous sa tutelle : un
établissement privé n'y a pas accès. L'accès d'expérimentation est soumis à des quotas par compte.

## 4. Les autres options

- **Un modèle hébergé par l'établissement ou l'académie** (serveur compatible OpenAI, par exemple
  Ollama ou vLLM) : les données ne quittent pas l'institution, mais il faut une machine capable de
  faire tourner un modèle qui appelle des outils de façon fiable, et quelqu'un pour l'administrer.
  Option envisagée pour plus tard ; non prise en charge aujourd'hui.
- **Un service commercial en ligne** : à n'envisager qu'après avoir vérifié les quatre exigences du
  §2 avec le délégué à la protection des données. Les grands services grand public ne les remplissent
  généralement pas (hébergement hors Union européenne, conservation des contenus). Non pris en charge
  aujourd'hui.
- **Un modèle exécuté dans le navigateur** : écarté, les postes des établissements n'ont pas la
  puissance nécessaire.

En cas de doute, ne renseignez pas la clé : l'assistant reste simplement inactif, et le reste de
Skolastix fonctionne normalement.
