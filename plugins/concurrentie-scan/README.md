# Concurrentie-scan

Een skill voor Claude die je concurrenten online onderzoekt en er één rapport
van maakt, met wat jij morgen anders kunt doen. Het voorwerk van een dag, in
ongeveer een kwartier. Lees het rapport na: het is een startpunt, geen meting.

## Wat het doet

1. Bekijkt drie tot vijf concurrenten in openbare bronnen:
   - hun website: belofte, doelgroep, USP's, wat sterk en zwak is;
   - prijzen die openbaar staan;
   - Google-reviews: score, aantal, en waar klanten blij of boos over zijn;
   - hun advertenties in de Meta Ad Library en het Google Ads Transparency Center;
   - vacatures (groeit het bedrijf?), vestigingsplaats en oprichtingsjaar.
2. Doet hetzelfde kort voor je eigen bedrijf, zodat je ernaast staat.
3. Maakt een rapport in PDF en HTML, in jouw kleuren:
   - samenvatting en drie tot vijf kansen, elk met een actie en een bron;
   - scorekaart van 1 tot 5 op zes punten;
   - reviews en prijzen naast elkaar, met de bron erbij;
   - wat hij niet kon vinden, in een eigen blok;
   - per concurrent een kaart, met de les voor jou;
   - alle bronnen met datum.
4. Draai je hem een maand later opnieuw, dan zet hij erin wat er veranderd is.

De skill kijkt alleen. Hij neemt nooit contact op met een concurrent, vult
geen formulieren in en vraagt geen offertes aan.

## Nodig

- Claude met Claude Code (inbegrepen bij Claude Pro, Max of Team), met
  webtoegang.
- Python 3. Er hoeft niets bij geïnstalleerd te worden.
- Voor Google-reviews en advertenties: Claude in Chrome (de browserextensie).
  Die gegevens laden pas in een echte browser. Zonder de extensie werkt de skill
  ook, maar mist het rapport ze grotendeels; hij zegt dan wat hij niet kon zien.
  De extensie vraagt de eerste keer toestemming voor Google en Facebook.
- Voor de PDF: Google Chrome, Chromium of Edge op je computer. Zonder krijg je
  het rapport als HTML en sla je het zelf op als PDF (Afdrukken → PDF).

## Installeren

In Claude Code:

```
/plugin marketplace add Dennis-star-create/visstick-plugins
/plugin install concurrentie-scan@visstick
```

## Eerste keer

```
claude "/concurrentie-scan"
```

De skill vraagt naar je bedrijf, je regio, je belangrijkste producten en je
concurrenten. Weet je die niet precies, dan stelt hij er drie voor. Hij schrijft
alles naar `~/concurrentie-scan/instellingen.md`. Het voorbeeld staat in
`plugins/concurrentie-scan/skills/concurrentie-scan/instellingen-voorbeeld.md`.

Het rapport komt in `~/concurrentie-scan/scans/<datum>/rapport.pdf`.

## Automatisch laten lopen

Eén keer per maand is genoeg. Draai hem eerst een paar keer met de hand. Wil je
hem daarna maandelijks laten lopen:

- **Mac:** maak een launchd-taak die `claude -p "/concurrentie-scan"` start,
  bijvoorbeeld op de eerste maandag van de maand.
- **Windows:** maak in Taakplanner een taak met hetzelfde commando.

Een geplande run gebruikt de concurrenten uit je instellingen en zet een kort
overzicht in `~/concurrentie-scan/laatste-overzicht.md`. Zonder Chrome-sessie
mist hij Google-reviews en advertenties grotendeels.

## Wat de skill nooit doet

- Contact opnemen met een concurrent, formulieren invullen of offertes aanvragen.
- Inloggen, accounts aanmaken of een betaalmuur omzeilen.
- Namen van reviewers, medewerkers of sollicitanten in het rapport zetten.
- Cijfers of prijzen verzinnen: wat hij niet vindt, staat er als "niet gevonden".
- Iets publiceren of versturen.
