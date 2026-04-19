from flask import Flask, render_template, request, redirect, url_for, send_file
import json
import os
import csv
import io
from datetime import datetime

app = Flask(__name__)

ARQUIVO_DADOS      = 'dados_frota.json'
ARQUIVO_MOTORISTAS = 'motoristas.json'

FATORES_EMISSAO = {
    'Diesel S10': 2.62,
    'Diesel B15': 2.47,
    'Gasolina':   2.29,
    'GNV':        1.99,
}

def carregar_dados():
    try:
        with open(ARQUIVO_DADOS, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {
            'historico':       [],
            'ranking_placas':  {},
            'total_co2_geral': 0.0,
            'total_km_geral':  0.0,
        }

def salvar_dados(dados):
    arquivo_temp = ARQUIVO_DADOS + '.tmp'
    with open(arquivo_temp, 'w', encoding='utf-8') as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(arquivo_temp, ARQUIVO_DADOS)

def carregar_motoristas():
    try:
        with open(ARQUIVO_MOTORISTAS, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def salvar_motoristas(motoristas):
    arquivo_temp = ARQUIVO_MOTORISTAS + '.tmp'
    with open(arquivo_temp, 'w', encoding='utf-8') as f:
        json.dump(motoristas, f, ensure_ascii=False, indent=2)
    os.replace(arquivo_temp, ARQUIVO_MOTORISTAS)

# ─────────────────────────────────────────────
#  PAGINA PRINCIPAL
# ─────────────────────────────────────────────
@app.route('/')
def index():
    return render_template('index.html', pagina='home')

# ─────────────────────────────────────────────
#  LANCAR VIAGEM
# ─────────────────────────────────────────────
@app.route('/lancar', methods=['GET', 'POST'])
def lancar():
    motoristas = carregar_motoristas()
    mensagem   = None

    if request.method == 'POST':
        matricula   = request.form['matricula'].strip().upper()
        placa       = request.form['placa'].strip().upper()
        combustivel = request.form['combustivel']
        km          = float(request.form['km'])
        consumo     = float(request.form['consumo'])

        litros     = km / consumo
        emissao    = litros * FATORES_EMISSAO[combustivel]
        emissao_km = emissao / km
        agora      = datetime.now()

        dados    = carregar_dados()
        registro = {
            'data':        agora.strftime('%d/%m/%Y'),
            'mes':         agora.strftime('%Y-%m'),
            'hora':        agora.strftime('%H:%M'),
            'matricula':   matricula,
            'placa':       placa,
            'combustivel': combustivel,
            'km':          km,
            'litros':      litros,
            'emissao':     emissao,
            'emissao_km':  emissao_km,
        }
        dados['historico'].append(registro)
        dados['total_co2_geral'] += emissao
        dados['total_km_geral']  += km
        dados['ranking_placas'][placa] = dados['ranking_placas'].get(placa, 0) + emissao
        salvar_dados(dados)

        mensagem = f'Lancamento salvo! Emissao: {emissao:.2f} kg CO2'

    return render_template('index.html',
        pagina='lancar',
        combustiveis=FATORES_EMISSAO.keys(),
        motoristas=motoristas,
        mensagem=mensagem
    )

# ─────────────────────────────────────────────
#  RELATORIO MENSAL
# ─────────────────────────────────────────────
@app.route('/relatorio-mensal')
def relatorio_mensal():
    dados      = carregar_dados()
    motoristas = carregar_motoristas()

    if not dados['historico']:
        return render_template('index.html', pagina='relatorio_mensal', sem_dados=True)

    meses_disponiveis = sorted({r['mes'] for r in dados['historico']}, reverse=True)
    mes_alvo          = request.args.get('mes', meses_disponiveis[0])
    registros_mes     = [r for r in dados['historico'] if r['mes'] == mes_alvo]

    co2_mes  = sum(r['emissao'] for r in registros_mes)
    km_mes   = sum(r['km']      for r in registros_mes)
    media_km = co2_mes / km_mes if km_mes else 0

    rank_placa = {}
    for r in registros_mes:
        rank_placa[r['placa']] = rank_placa.get(r['placa'], 0) + r['emissao']
    rank_placa = sorted(rank_placa.items(), key=lambda x: x[1], reverse=True)

    for r in registros_mes:
        r['nome_motorista'] = motoristas.get(r['matricula'], {}).get('nome', '-')

    return render_template('index.html',
        pagina='relatorio_mensal',
        meses=meses_disponiveis,
        mes_alvo=mes_alvo,
        registros=registros_mes,
        co2_mes=round(co2_mes, 2),
        km_mes=round(km_mes, 1),
        media_km=round(media_km, 4),
        total_viagens=len(registros_mes),
        rank_placa=rank_placa,
    )

# ─────────────────────────────────────────────
#  RELATORIO GERAL
# ─────────────────────────────────────────────
@app.route('/relatorio-geral')
def relatorio_geral():
    dados      = carregar_dados()
    motoristas = carregar_motoristas()

    if not dados['historico']:
        return render_template('index.html', pagina='relatorio_geral', sem_dados=True)

    total_co2 = dados['total_co2_geral']
    total_km  = dados['total_km_geral']
    media_km  = total_co2 / total_km if total_km else 0
    rank_placa = sorted(dados['ranking_placas'].items(), key=lambda x: x[1], reverse=True)

    for r in dados['historico']:
        r['nome_motorista'] = motoristas.get(r['matricula'], {}).get('nome', '-')

    return render_template('index.html',
        pagina='relatorio_geral',
        total_co2=round(total_co2, 2),
        total_km=round(total_km, 1),
        media_km=round(media_km, 4),
        total_viagens=len(dados['historico']),
        rank_placa=rank_placa,
        historico=dados['historico'],
    )

# ─────────────────────────────────────────────
#  REMOVER LANCAMENTO
# ─────────────────────────────────────────────
@app.route('/remover', methods=['GET', 'POST'])
def remover():
    dados    = carregar_dados()
    mensagem = None

    if request.method == 'POST':
        idx = int(request.form['idx'])
        registro = dados['historico'][idx]

        dados['total_co2_geral'] -= registro['emissao']
        dados['total_km_geral']  -= registro['km']
        dados['ranking_placas'][registro['placa']] -= registro['emissao']

        if dados['ranking_placas'][registro['placa']] <= 0:
            del dados['ranking_placas'][registro['placa']]

        dados['historico'].pop(idx)
        salvar_dados(dados)
        mensagem = 'Lancamento removido com sucesso!'
        dados    = carregar_dados()

    ultimos = list(enumerate(dados['historico']))[-10:]

    return render_template('index.html',
        pagina='remover',
        ultimos=ultimos,
        mensagem=mensagem,
    )

# ─────────────────────────────────────────────
#  CADASTRO DE MOTORISTAS
# ─────────────────────────────────────────────
@app.route('/motoristas', methods=['GET', 'POST'])
def motoristas_page():
    motoristas = carregar_motoristas()
    mensagem   = None

    if request.method == 'POST':
        acao = request.form.get('acao')

        if acao == 'cadastrar':
            matricula = request.form['matricula'].strip().upper()
            nome      = request.form['nome'].strip().upper()
            turno     = request.form['turno']
            if matricula and nome:
                motoristas[matricula] = {'nome': nome, 'turno': turno}
                salvar_motoristas(motoristas)
                mensagem = f'Motorista {nome} cadastrado com sucesso!'

        elif acao == 'remover':
            matricula = request.form['matricula']
            if matricula in motoristas:
                del motoristas[matricula]
                salvar_motoristas(motoristas)
                mensagem = 'Motorista removido!'

    return render_template('index.html',
        pagina='motoristas',
        motoristas=motoristas,
        mensagem=mensagem,
    )

# ─────────────────────────────────────────────
#  EXPORTAR RELATORIO
# ─────────────────────────────────────────────
@app.route('/exportar')
def exportar():
    dados      = carregar_dados()
    motoristas = carregar_motoristas()
    formato    = request.args.get('formato', 'csv')

    if not dados['historico']:
        return redirect(url_for('index'))

    if formato == 'csv':
        output = io.StringIO()
        campos = ['Data', 'Hora', 'Matricula', 'Motorista', 'Placa', 'Combustivel', 'Km', 'Litros', 'Emissao_kg', 'Emissao_km']
        writer = csv.DictWriter(output, fieldnames=campos)
        writer.writeheader()
        for r in dados['historico']:
            writer.writerow({
                'Data':        r['data'],
                'Hora':        r['hora'],
                'Matricula':   r['matricula'],
                'Motorista':   motoristas.get(r['matricula'], {}).get('nome', '-'),
                'Placa':       r['placa'],
                'Combustivel': r['combustivel'],
                'Km':          r['km'],
                'Litros':      round(r['litros'], 2),
                'Emissao_kg':  round(r['emissao'], 2),
                'Emissao_km':  round(r['emissao_km'], 4),
            })
        output.seek(0)
        return send_file(
            io.BytesIO(output.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name='relatorio_frota.csv'
        )

    else:
        linhas = ['RELATORIO GERAL DA FROTA', '=' * 50, '']
        linhas.append(f"Total CO2  : {dados['total_co2_geral']:.2f} kg")
        linhas.append(f"Total km   : {dados['total_km_geral']:.1f} km")
        linhas.append(f"Viagens    : {len(dados['historico'])}")
        linhas.append('')
        linhas.append('HISTORICO DETALHADO')
        linhas.append('-' * 50)
        for r in dados['historico']:
            nome = motoristas.get(r['matricula'], {}).get('nome', '-')
            linhas.append(
                f"{r['data']} {r['hora']} | {r['matricula']} ({nome}) | "
                f"{r['placa']} | {r['combustivel']} | "
                f"{r['km']:.1f} km | {r['emissao']:.2f} kg CO2"
            )
        conteudo = '\n'.join(linhas)
        return send_file(
            io.BytesIO(conteudo.encode('utf-8')),
            mimetype='text/plain',
            as_attachment=True,
            download_name='relatorio_frota.txt'
        )

if __name__ == '__main__':
    app.run(debug=True)