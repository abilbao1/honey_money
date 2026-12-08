# Guía de usuario de Honey Money

> **Para empezar:** arranca la aplicación con `honey_money ui`, o prueba una demostración sin red ni claves con `honey_money demo`. Tus datos se guardan en la carpeta `data/` de tu ordenador.

---

## Qué es Honey Money (y qué no es)

**Honey Money** es una aplicación local y gratuita para un inversor particular que quiere descubrir empresas cotizadas en Estados Unidos, analizarlas a fondo y seguir su cartera y su lista de vigilancia de forma ordenada, sin ruido ni pantallas sobrecargadas.

![Portada de Honey Money en modo demo, con datos ficticios](images/demo_portada.png)

La herramienta te ayuda a responder tres preguntas prácticas:

1. **¿Encaja esta empresa en una de mis estrategias?** (calidad del negocio, balance, crecimiento y precio razonable).
2. **¿Qué tiene que ocurrir para justificar su precio actual?** (rango de valor estimado bajo tres escenarios explícitos: bajista, normal y alcista).
3. **¿Qué hechos concretos me avisarían de que la tesis ya no se sostiene?** (reglas medibles de seguimiento y criterios de salida).

### Lo que Honey Money NO es

- **No es asesoramiento financiero.** La aplicación no conoce tu situación personal, tus impuestos ni tu tolerancia al riesgo. Nunca te dirá «compra X» ni «vende Y».
- **Lenguaje honesto.** En toda la app verás expresiones como *«cumple los criterios de la estrategia»*, *«rango de valor estimado»* o *«conviene revisar la posición»*. Toda decisión de inversión es tuya y conlleva riesgo de pérdida de capital.
- **No es un bróker.** No ejecuta órdenes ni se conecta a tu cuenta bancaria: tú operas en tu bróker habitual y registras tus operaciones aquí para llevar el control.
- **Solo empresas de Estados Unidos.** Los datos contables proceden de la comisión del mercado estadounidense (SEC), por lo que la cobertura está centrada en compañías que presentan informes allí.

---

## Cómo usar esta guía

La guía está dividida en siete capítulos cortos pensados para leerse en orden la primera vez o consultarse por separado cuando tengas una duda concreta:

| Capítulo | Qué encontrarás dentro |
|---|---|
| [El recorrido de una empresa](usuario/recorrido.md) | Las siete etapas de principio a fin: Macro, FAST, DEEP, Análisis técnico, Watchlist o Cartera, Seguimiento y Salida. Qué ves y qué decides en cada una. |
| [Las tres estrategias](usuario/estrategias.md) | *Value Investing*, *Compounders* y *Small Caps* en lenguaje llano: qué buscan, qué miran, por qué sus umbrales son distintos según el estudio histórico y cuándo proponen salir. |
| [Con LLM o en modo mecánico](usuario/ia-y-modo-mecanico.md) | Qué aporta el asistente de IA de tu suscripción (sin API de pago), cómo elegirlo, cómo leer un análisis mecánico de «fiabilidad baja» y qué ocurre al cambiar de modo. |
| [Datos, privacidad y vigencia](usuario/datos-y-vigencia.md) | De dónde salen los datos, qué guarda tu base local, qué se conserva siempre y qué se limpia, copias de seguridad y plazos de vigencia de cada análisis. |
| [Rutinas recomendadas](usuario/rutinas.md) | Qué hacer en una semana tranquila (en pocos minutos) y cómo actuar con disciplina en días de caídas fuertes o volatilidad alta. |
| [Guía de pantallas](usuario/pantallas.md) | Para qué sirve cada pantalla y qué acciones puedes realizar desde ella. |
| [Glosario y limitaciones](usuario/glosario-y-limites.md) | Explicación sencilla de los términos que verás en pantalla (CIK, vProf, DCF inverso, doble confirmación, TWR, TIR…) y límites conocidos de la herramienta. |

---

## Leer esta guía en el navegador

Además de leerla en GitHub, puedes abrir esta guía como una web en tu ordenador, con buscador y menú lateral:

```bash
pip install -e ".[docs]"
python -m mkdocs serve
```

Después abre `http://127.0.0.1:8000` en el navegador. Si tienes la aplicación abierta en ese mismo puerto, usa otro: `python -m mkdocs serve -a 127.0.0.1:8001`.
