
<p align="center">
  <img src="GeoRuralSC/icone_georuralsc.png" width="150" alt="GeoRural">
</p>

<h1 align="center">GeoRural</h1>

<h3 align="center">Inteligência Territorial Rural</h3>

<p align="center">
  Geoprocessamento • Agrimensura • Análise Territorial
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Versão-1.0.6-A7CFA0">
  <img src="https://img.shields.io/badge/QGIS-3.44%2B-589632">
  <img src="https://img.shields.io/badge/Python-PyQGIS-3776AB">
  <img src="https://img.shields.io/badge/Licença-GPL--3.0-B5C13C">
  <img src="https://img.shields.io/badge/Status-Experimental-orange">
</p>

---

## Sobre o projeto

O **GeoRural** é um complemento de código aberto desenvolvido para o QGIS para análise de informações territoriais rurais no Brasil. A aba **Estados** permite consultar municípios de todas as unidades da federação usando a malha municipal nacional do IBGE e bases CAR e SIGEF organizadas por UF.

O projeto surgiu da necessidade de reunir diferentes bases geoespaciais em um único ambiente de trabalho, facilitando a consulta, a interpretação e a análise espacial de imóveis rurais.

A ferramenta integra informações do Cadastro Ambiental Rural (CAR), do Sistema de Gestão Fundiária (SIGEF) e das bases territoriais do Instituto Brasileiro de Geografia e Estatística (IBGE).

Seu desenvolvimento integra as atividades acadêmicas do curso Técnico em Geoprocessamento do Instituto Federal de Santa Catarina (IFSC), associando programação, geotecnologias e aplicações profissionais da agrimensura.

## Objetivos

- Integrar bases de informações territoriais rurais.
- Facilitar a identificação e a consulta de imóveis rurais.
- Automatizar procedimentos de análise espacial.
- Auxiliar na identificação de possíveis confrontantes.
- Apoiar estudos de georreferenciamento e regularização fundiária.
- Incentivar o desenvolvimento de soluções geoespaciais de código aberto.

## Funcionalidades

| Módulo | Funcionalidade |
| --- | --- |
| CAR | Consulta e identificação de imóveis cadastrados |
| SIGEF | Consulta e análise de parcelas rurais |
| IBGE | Seleção e delimitação territorial por município |
| Análise espacial | Integração e comparação entre bases CAR e SIGEF |
| Confrontantes | Identificação espacial de possíveis imóveis confrontantes |
| Relatórios | Geração de relatórios de confrontantes em PDF |
| Integridade | Verificação da integridade da base CAR |
| Atualização | Verificação de informações de atualização da base CAR |
| Cartografia | Aplicação de simbologia temática |

## Tecnologias utilizadas

- QGIS
- Python
- PyQGIS
- PyQt
- GeoPackage
- Sistemas de Informações Geográficas (SIG)
- Análise espacial vetorial
- Programação modular

## Bases de dados

O GeoRural utiliza informações provenientes de bases institucionais. A cobertura da consulta por município depende da disponibilidade e da configuração das bases para a UF selecionada.

| Instituição | Base de dados |
| --- | --- |
| SICAR | Cadastro Ambiental Rural |
| INCRA | Sistema de Gestão Fundiária |
| IBGE | Malha territorial municipal |

### Fontes institucionais

- [SICAR — Consulta Pública](https://consulta.car.gov.br/)
- [SIGEF — INCRA](https://sigef.incra.gov.br/)
- [IBGE — Geociências](https://www.ibge.gov.br/geociencias.html)

As bases geográficas não estão incluídas neste repositório e devem ser obtidas e configuradas pelo usuário. Use a malha municipal nacional do IBGE (`MUNICIPIOS_BR`, em EPSG:4674) e configure as bases CAR e SIGEF correspondentes às UFs que serão consultadas.

## Requisitos

- QGIS 3.44 ou superior, sujeito à compatibilidade.
- Ambiente Python disponibilizado pelo QGIS.
- Bases geográficas compatíveis com o complemento.
- Espaço de armazenamento adequado para os arquivos geoespaciais.

Ambiente utilizado durante o desenvolvimento:

**QGIS 3.44.7 — Solothurn**

## Instalação

O complemento encontra-se em fase experimental.

A versão instalável está disponível na seção [Releases](https://github.com/leticianery193/GeoRural-SC/releases).

Para instalar:

1. Baixar o arquivo ZIP instalável do GeoRuralSC.
2. Abrir o QGIS.
3. Acessar Complementos > Gerenciar e Instalar Complementos.
4. Selecionar Instalar a partir do ZIP.
5. Selecionar o arquivo baixado.
6. Instalar e ativar o complemento.
7. Configurar as bases geográficas.

## Configuração das bases

Após a instalação, abra **Complementos > GeoRuralSC > Configurar bases do GeoRuralSC** para selecionar os GeoPackages CAR e SIGEF e a malha municipal nacional do IBGE. A malha deve conter as camadas/campos esperados e estar em EPSG:4674.

| Base | Camada | Campos principais |
| --- | --- | --- |
| CAR | `AREA_IMOVEL` | `municipio`, `cod_imovel` |
| SIGEF | `SIGEF_PARCELAS` | `parcela_codigo`, `status`, `municipio_id` |
| IBGE nacional | `MUNICIPIOS_BR` | `CD_MUN`, `NM_MUN`, `CD_UF` (EPSG:4674) |

Na aba **Estados**, selecione a UF e o município. Para carregar automaticamente as bases estaduais, configure uma pasta raiz com uma subpasta por sigla de UF e estes arquivos:

```text
<pasta-raiz>/
  <UF>/
    <UF>_AREA_IMOVEL.gpkg
    <UF>_SIGEF_PARCELAS.gpkg
```

Cada GeoPackage CAR deve conter `AREA_IMOVEL`; o GeoPackage SIGEF deve conter `SIGEF_PARCELAS`. A camada SIGEF `SIGEF_PARCELAS_SC` também é aceita para compatibilidade com bases existentes. A consulta depende de dados e esquemas compatíveis para a UF escolhida.

## Estrutura do projeto

    GeoRural-SC/
    ├── GeoRuralSC/
    │   ├── dados/
    │   │   └── metadados/
    │   │       └── car_sc.json
    │   ├── src/
    │   │   ├── analise_confrontantes.py
    │   │   ├── analise_espacial_car_sigef.py
    │   │   ├── carregar_car.py
    │   │   ├── carregar_municipios_ibge.py
    │   │   ├── carregar_sigef.py
    │   │   ├── filtrar_sigef.py
    │   │   ├── identificar_car.py
    │   │   ├── identificar_sigef.py
    │   │   ├── metadados_car.py
    │   │   ├── painel_geocar.py
    │   │   ├── relatorio_confrontantes_pdf.py
    │   │   ├── simbologia_car.py
    │   │   ├── simbologia_sigef.py
    │   │   ├── verificar_atualizacao_car.py
    │   │   └── verificar_integridade_car.py
    │   ├── __init__.py
    │   ├── icone_georuralsc.png
    │   ├── metadata.txt
    │   └── plugin.py
    ├── LICENSE
    └── README.md

## Aplicações

O GeoRuralSC foi desenvolvido como ferramenta de apoio a atividades relacionadas a:

- Agrimensura e topografia.
- Georreferenciamento de imóveis rurais.
- Regularização fundiária.
- Geoprocessamento aplicado.
- Planejamento territorial.
- Estudos ambientais.
- Análises técnicas preliminares.

## Limitações e responsabilidade técnica

O GeoRuralSC é uma ferramenta auxiliar de análise territorial.

Os resultados dependem da qualidade, da atualização e da precisão das bases utilizadas.

As informações do CAR possuem natureza declaratória e não constituem comprovação de propriedade.

A identificação espacial de possíveis confrontantes não substitui a análise documental, registral ou o levantamento de campo.

Os resultados não substituem procedimentos oficiais de certificação, levantamentos topográficos ou a responsabilidade técnica de profissionais habilitados.

## Desenvolvimento futuro

- [ ] Ampliação dos testes de compatibilidade.
- [ ] Aprimoramento da documentação técnica.
- [ ] Otimização do processamento de grandes bases.
- [ ] Aprimoramento das análises espaciais.
- [ ] Ampliação dos testes com bases estaduais de diferentes UFs.

## Contribuições

Sugestões, relatos de erros e propostas de melhorias são bem-vindos.

Utilize a seção [Issues](https://github.com/leticianery193/GeoRural-SC/issues) para contribuir com o desenvolvimento do projeto.

## Autoria

**Letícia Nery Rodrigues**

- Engenheira de Aquicultura — UFSC
- Especialista em Engenharia de Segurança do Trabalho
- Técnica em Agrimensura
- Formação em andamento em Geoprocessamento — IFSC

**Eng. Letícia Nery — Engenharia e Geotecnologias**

Contato: leticianeryro@gmail.com

[GitHub](https://github.com/leticianery193)

[Portfólio profissional](https://www.behance.net/engletcianery)

## Licença

Este projeto é distribuído sob a licença GNU General Public License v3.0 (GPL-3.0).

---

<p align="center">
  <strong>GeoRural — Inteligência Territorial Rural</strong>
</p>

<p align="center">
  Desenvolvido em Santa Catarina, Brasil — 2026.
</p>
