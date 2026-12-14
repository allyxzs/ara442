"""Consumidor de exemplo com riscos plantados para o scan de código.

NÃO é código do ARA 442: é material de demonstração para
`./bin/ara442 scan exemplos/` encontrar achados C01/C03.
"""

# auto_ack=True aqui é só comentário e não deve virar achado.


def registrar(canal, fila, tratar):
    canal.basic_consume(queue=fila, on_message_callback=tratar, auto_ack=True)


def publicar(canal, corpo):
    canal.basic_publish(exchange="", routing_key="pagamentos", body=corpo)
