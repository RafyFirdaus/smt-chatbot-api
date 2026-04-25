const qrcode = require('qrcode-terminal');
const { Client, LocalAuth } = require('whatsapp-web.js');
const axios = require('axios');

// Inisialisasi client WhatsApp dengan LocalAuth untuk menyimpan sesi
const client = new Client({
    authStrategy: new LocalAuth({
        dataPath: '.wwebjs_auth'
    })
});

// Event listener untuk memunculkan QR Code di terminal
client.on('qr', (qr) => {
    console.log('Scan QR Code ini menggunakan WhatsApp Anda:');
    qrcode.generate(qr, { small: true });
});

// Event listener saat client berhasil terhubung
client.on('ready', () => {
    console.log('Client is ready!');
});

// Helper untuk menyensor nomor telepon (misal: 6281xxxx123)
function censorNumber(number) {
    if (!number) return 'Unknown';
    const numStr = number.replace('@c.us', '');
    if (numStr.length <= 4) return numStr;
    const start = numStr.slice(0, 4);
    const end = numStr.slice(-3);
    return `${start}${'x'.repeat(Math.max(0, numStr.length - 7))}${end}`;
}

// Event listener untuk pesan masuk
client.on('message', async (message) => {
    // Anti-Looping: Dilarang membalas pesan dari nomor bot itu sendiri
    if (message.fromMe) return;

    // Tipe Pesan: HANYA memproses pesan teks
    if (message.hasMedia) {
        await message.reply('Maaf, bot saat ini hanya dapat memproses pesan berupa teks.');
        return;
    }

    const sessionId = message.from;
    const textMsg = message.body;
    const censoredNum = censorNumber(sessionId);

    try {
        // Meneruskan pesan ke FastAPI (Port 8000)
        const response = await axios.post('http://localhost:8000/chat', {
            message: textMsg,
            session_id: sessionId
        }, {
            timeout: 15000 // Timeout 15 detik
        });

        const replyData = response.data;
        const botReply = replyData.reply;
        const source = replyData.source || 'unknown';

        // Privacy: Log nomor disensor dan sumber jawaban
        console.log(`[${censoredNum}] source: ${source}`);

        // Balas pesan ke user WA
        if (botReply) {
            await message.reply(botReply);
        }

    } catch (error) {
        // Penanganan Error & Timeout
        console.error(`[${censoredNum}] Error: ${error.message}`);
        await message.reply('Maaf, server sedang sibuk. Mohon coba beberapa saat lagi.');
    }
});

// Memulai client
client.initialize();

// Graceful Shutdown
process.on('SIGINT', async () => {
    console.log('\nMematikan WhatsApp client secara aman...');
    try {
        await client.destroy();
        console.log('Client destroyed. Exiting...');
        process.exit(0);
    } catch (err) {
        console.error('Error during shutdown:', err);
        process.exit(1);
    }
});
