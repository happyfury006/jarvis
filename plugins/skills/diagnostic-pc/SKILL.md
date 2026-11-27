---
name: diagnostic-pc
description: Diagnostiquer un problème de PC Windows (lenteur, chauffe, disque plein, réseau, plantage) à partir de mesures réelles, puis proposer des solutions sûres, de la plus simple à la plus lourde.
---
# Diagnostic PC

## Méthode
1. **Symptôme précis** : quoi, depuis quand, toujours ou dans une situation particulière (jeu, Jarvis
   en train de parler, au démarrage) ?
2. **Mesurer** : pc_status. Puis, selon la piste, pc_check (réseau, demarrage, gros_dossiers,
   pilotes_gpu, mises_a_jour, erreurs_systeme, tailscale, temperature_gpu).
3. **Interpréter** en citant les chiffres, et ne proposer que des causes compatibles avec eux.
4. **Solutions** de la plus sûre à la plus lourde. Pour chacune : ce qu'elle fait, le risque, comment revenir en arrière.

## Repères
- **RAM > 85 %** : identifier le gros consommateur (navigateur à 40 onglets, jeu resté ouvert).
  Sur ce PC, Ollama (modèle local chargé) et Whisper occupent normalement plusieurs Go de RAM ou de VRAM :
  c'est attendu. Le modèle local se décharge seul au bout de 2 minutes sans usage.
- **CPU à 100 % au repos** : processus en cause ; mise à jour Windows ou antivirus en cours = normal et temporaire.
- **GPU chaud (> 83 °C en charge)** : poussière, courbe de ventilateurs, emplacement du PC.
  Au repos il ne devrait pas dépasser ~50 °C.
- **Disque < 10 % libre** : gros_dossiers, puis Nettoyage de disque / Stockage > Recommandations de
  nettoyage, Téléchargements, caches de jeux, modèles Ollama inutilisés (`ollama list` puis `ollama rm`).
- **Démarrage lent** : programmes au démarrage (Gestionnaire des tâches > Applications de démarrage).
  Garder Jarvis, Tailscale et Ollama.
- **Réseau** : la machine voit-elle la passerelle ? le DNS répond-il ? Wi-Fi ou câble ? Redémarrer la box
  avant de toucher aux réglages Windows.
- **Plantages ou écran bleu** : erreurs_systeme (ID 41 = coupure brutale ; WHEA = matériel ; nvlddmkm =
  pilote NVIDIA → réinstaller proprement le pilote depuis le site NVIDIA).
- **Accès depuis le Mac impossible** : pc_check tailscale. Jarvis doit être lancé sur le PC, et
  `tailscale serve` doit être actif.

## Interdits
Pas de « nettoyeurs » ou « optimiseurs » tiers, pas de modification du registre trouvée sur un forum,
pas de désactivation de Defender, pas de suppression dans C:\Windows.
