const chatHistory = document.getElementById('chatHistory');
const userInput = document.getElementById('userInput');
const lightbox = document.getElementById('lightbox');
const lightboxImg = document.getElementById('lightboxImg');

// Hàm cuộn chat xuống đáy
function scrollToBottom() {
    chatHistory.scrollTop = chatHistory.scrollHeight;
}

// Hàm mở rộng xem ảnh full size
function openLightbox(src) {
    lightboxImg.src = src;
    lightbox.classList.add('active');
}

function closeLightbox() {
    lightbox.classList.remove('active');
}

// Sử dụng gợi ý nhanh
function useSuggested(element) {
    userInput.value = element.innerText;
    userInput.focus();
}

// Định dạng thời gian hiển thị
function getCurrentTime() {
    const now = new Date();
    return now.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
}

// Hàm gửi tin nhắn chính
async function sendMessage() {
    const text = userInput.value.trim();
    if (!text) return;

    // Xóa nội dung trong ô nhập liệu
    userInput.value = '';

    // Thêm tin nhắn của User vào chat
    appendMessage(text, 'user');
    scrollToBottom();

    // Thêm hiệu ứng typing của bot
    const typingIndicator = appendTypingIndicator();
    scrollToBottom();

    const startTime = Date.now();

    try {
        // Gọi API backend chat
        const res = await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: text })
        });

        if (!res.ok) {
            throw new Error('Lỗi máy chủ');
        }

        const data = await res.json();
        
        // Tính toán độ trễ tối thiểu (1.5 giây) để tạo cảm giác tự nhiên
        const elapsed = Date.now() - startTime;
        const minDelay = 1500;
        if (elapsed < minDelay) {
            await new Promise(resolve => setTimeout(resolve, minDelay - elapsed));
        }

        // Xóa hiệu ứng typing
        typingIndicator.remove();

        // Tạo bubble của bot (chỉ hiển thị ảnh)
        appendBotResponse(data);
    } catch (err) {
        console.error(err);
        typingIndicator.remove();
        appendMessage('Có lỗi xảy ra khi kết nối máy chủ. Vui lòng thử lại sau.', 'bot');
    }
    scrollToBottom();
}

function appendMessage(text, sender) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `message ${sender}`;
    msgDiv.innerHTML = `
        <div class="message-bubble">${text}</div>
        <span class="message-time">${getCurrentTime()}</span>
    `;
    chatHistory.appendChild(msgDiv);
}

function appendTypingIndicator() {
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message bot';
    msgDiv.innerHTML = `
        <div class="message-bubble">
            <div class="typing-indicator">
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
            </div>
        </div>
    `;
    chatHistory.appendChild(msgDiv);
    return msgDiv;
}

function appendBotResponse(data) {
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message bot';
    
    let htmlContent = '';
    
    // Nếu có ảnh chụp đính kèm (fbid hợp lệ), chỉ hiển thị ảnh, fbid và độ khớp
    if (data.fbid) {
        const scorePercentage = Math.round(data.score * 100);
        htmlContent = `
            <div class="image-card" onclick="openLightbox('${data.image_url}')">
                <img src="${data.image_url}" alt="Screenshot comment">
                <div class="image-card-meta">
                    <span>FBID: ${data.fbid}</span>
                    <span class="badge-score">Độ khớp: ${scorePercentage}%</span>
                </div>
            </div>
        `;
    } else {
        htmlContent = `<div class="message-bubble">${data.quote}</div>`;
    }
    
    htmlContent += `<span class="message-time">${getCurrentTime()}</span>`;
    msgDiv.innerHTML = htmlContent;
    chatHistory.appendChild(msgDiv);
}
