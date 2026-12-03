import asyncio
import os
import tempfile

import bot


async def run_tests() -> None:
    path = tempfile.mktemp(suffix=".db")
    database = bot.Database(path)
    await database.setup()

    await database.set_afk_config(1, 20, 5)
    assert await database.get_afk_config(1) == (1, 20, 5)

    await database.set_auto_role_config(1, 30)
    assert await database.get_auto_role_config(1) == (1, 30)

    suggestion_id = await database.create_suggestion(1, 40, 50, "Adicionar um canal de novidades")
    await database.set_suggestion_message(suggestion_id, 60)
    changed, up, down = await database.vote_suggestion(suggestion_id, 70, 1)
    assert (changed, up, down) == (True, 1, 0)
    changed, up, down = await database.vote_suggestion(suggestion_id, 70, -1)
    assert (changed, up, down) == (True, 0, 1)
    assert len(await database.get_open_suggestions()) == 1

    await database.audit_config(1, 99, "teste", "configuração de teste")
    os.remove(path)

    command_names = {command.name for command in bot.bot.tree.get_commands()}
    expected = {"sugestao", "configurarautorole", "statusbot", "prioridadeticket", "configurarafk"}
    assert expected <= command_names, command_names
    print("OK: banco, votação, autorole, auditoria e comandos novos")


if __name__ == "__main__":
    asyncio.run(run_tests())
