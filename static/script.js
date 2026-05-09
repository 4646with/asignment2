const chatBox = document.getElementById('chat-box');
const userInput = document.getElementById('user-input');
const sendBtn = document.getElementById('send-btn');

function appendMessage(sender, text) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `message ${sender}`;

    const safeText = String(text).replace(/\n/g, '<br>');
    msgDiv.innerHTML = `
        <div class="avatar">${sender === 'user' ? 'Me' : 'AI'}</div>
        <div class="content">${safeText}</div>
    `;

    chatBox.appendChild(msgDiv);
    chatBox.scrollTop = chatBox.scrollHeight;
}

function showTyping() {
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message system typing-msg';
    msgDiv.innerHTML = `
        <div class="avatar">AI</div>
        <div class="typing-indicator">
            <span></span><span></span><span></span>
        </div>
    `;
    chatBox.appendChild(msgDiv);
    chatBox.scrollTop = chatBox.scrollHeight;
    return msgDiv;
}

async function sendMessage() {
    const text = userInput.value.trim();
    if (!text) return;

    appendMessage('user', text);
    userInput.value = '';
    const typingIndicator = showTyping();

    try {
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ query: text })
        });

        typingIndicator.remove();

        const data = await response.json();
        if (response.ok) {
            appendMessage('system', data.answer);
            return;
        }

        appendMessage('system', `错误：${data.error || '请求失败，请稍后再试。'}`);
    } catch (error) {
        typingIndicator.remove();
        appendMessage('system', '网络错误：无法连接到后端服务。');
    }
}

sendBtn.addEventListener('click', sendMessage);
userInput.addEventListener('keypress', (event) => {
    if (event.key === 'Enter') {
        sendMessage();
    }
});
