async function loadMember(uid) {
    const res = await fetch(`http://127.0.0.1:8000/whois/${uid}`);
    return await res.json();
}

async function showMembers() {
    const tbody = document.querySelector("#members-table tbody");
    tbody.innerHTML = "";

    // مثال: UID تجريبي
    const uids = [123456789012345678];
    for (const uid of uids) {
        const member = await loadMember(uid);
        const tr = document.createElement("tr");
        tr.innerHTML = `<td>${member.id}</td>
                        <td>${member.name}#${member.discriminator}</td>
                        <td>${member.roles.join(", ")}</td>
                        <td>
                        <button onclick="mute(${member.id})">Mute</button>
                        <button onclick="unmute(${member.id})">Unmute</button>
                        <button onclick="kick(${member.id})">Kick</button>
                        <button onclick="ban(${member.id})">Ban</button>
                        </td>`;
        tbody.appendChild(tr);
    }
}

async function mute(uid) {
    await fetch("http://127.0.0.1:8000/members/mute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ uid: uid, role_id: 123456789012345678 })
    });
}

async function unmute(uid) {
    await fetch("http://127.0.0.1:8000/members/unmute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ uid: uid, role_id: 123456789012345678 })
    });
}

async function kick(uid) {
    await fetch("http://127.0.0.1:8000/members/kick", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ uid: uid })
    });
}

async function ban(uid) {
    await fetch("http://127.0.0.1:8000/members/ban", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ uid: uid })
    });
}

showMembers();
