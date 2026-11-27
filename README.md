
<p align="center">
  <img src="GeoRuralSC/icone_georuralsc.png" width="150" alt="GeoRuralSC">
</p>

<h1 align="center">GeoRuralSC</h1>

<h3 align="center">Inteligência Territorial Rural</h3>

<p align="center">
  Geoprocessamento • Agrimensura • Análise Territorial
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Versão-1.0.2-A7CFA0">
  <img src="https://img.shields.io/badge/QGIS-3.44%2B-589632">
  <img src="https://img.shields.io/badge/Python-PyQGIS-3776AB">
  <img src="https://img.shields.io/badge/Licença-GPL--3.0-B5C13C">
  <img src="https://img.shields.io/badge/Status-Experimental-orange">
</p>

---

## Sobre o projeto

O **GeoRuralSC** é um complemento de código aberto desenvolvido para o QGIS, destinado à análise integrada de informações territoriais rurais no estado de Santa Catarina.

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

O GeoRuralSC utiliza informações provenientes de bases institucionais.

| Instituição | Base de dados |
| --- | --- |
| SICAR | Cadastro Ambiental Rural |
| INCRA | Sistema de Gestão Fundiária |
| IBGE | Malha territorial municipal |

### Fontes institucionais

- [SICAR — Consulta Pública](https://consulta.car.gov.br/)
- [SIGEF — INCRA](https://sigef.incra.gov.br/)
- [IBGE — Geociências](https://www.ibge.gov.br/geociencias.html)

As bases geográficas não estão incluídas neste repositório e devem ser obtidas e configuradas pelo usuário.

## Requisitos

- QGIS 3.44 ou superior, sujeito à compatibilidade.
- Ambiente Python disponibilizado pelo QGIS.
- Bases geográficas compatíveis com o complemento.
- Espaço de armazenamento adequado para os arquivos geoespaciais.

Ambiente utilizado durante o desenvolvimento:

**QGIS 3.44.7 — Solothurn**

## Instalação

O complemento encontra-se em fase experimental.

A versão instalável será disponibilizada na seção [Releases](https://github.com/leticianery193/GeoRural-SC/releases), após os testes de distribuição.

O procedimento previsto para instalação é:

1. Baixar o arquivo ZIP instalável do GeoRuralSC.
2. Abrir o QGIS.
3. Acessar Complementos > Gerenciar e Instalar Complementos.
4. Selecionar Instalar a partir do ZIP.
5. Selecionar o arquivo baixado.
6. Instalar e ativar o complemento.
7. Configurar as bases geográficas.

## Configuração das bases

Após a instalação, utilize a opção de configuração das bases do GeoRuralSC para indicar os arquivos GeoPackage correspondentes.

| Base | Nome esperado da camada |
| --- | --- |
| CAR | AREA_IMOVEL |
| SIGEF | SIGEF_PARCELAS_SC |
| IBGE | MUNICIPIOS_SC ou sc_municipios_2025 |

A documentação detalhada de preparação das bases será complementada durante os testes de distribuição.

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
- [ ] Expansão da cobertura territorial.
- [ ] Publicação no repositório oficial de complementos do QGIS.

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
  <strong>GeoRuralSC — Inteligência Territorial Rural</strong>
</p>

<p align="center">
  Desenvolvido em Santa Catarina, Brasil — 2026.
</p>
