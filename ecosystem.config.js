// Servicos do servidor. O frontend nao aparece aqui: ele e compilado e entregue pelo nginx.
const path = require("path");

const backendDir = path.join(__dirname, "backend");
const leitorDir = path.join(backendDir, "sistema-correcao");

const comum = {
  interpreter: "none",
  autorestart: true,
  restart_delay: 3000,
  time: true,
  env: { PYTHONUNBUFFERED: "1", PYTHONUTF8: "1" }
};

module.exports = {
  apps: [
    {
      ...comum,
      name: "corretor_correcao",
      cwd: leitorDir,
      script: path.join(backendDir, ".venv-leitor", "bin", "gunicorn"),
      args: "--workers 2 --timeout 180 --bind 127.0.0.1:5000 app:app"
    },
    {
      ...comum,
      name: "corretor_api",
      cwd: backendDir,
      script: path.join(backendDir, ".venv-correcao", "bin", "gunicorn"),
      args: "--workers 2 --threads 4 --timeout 180 --bind 127.0.0.1:3005 app:app"
    }
  ]
};
