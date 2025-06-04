// app.js – Alexa Event Logger (starter)

import Alexa, { getRequestType, getIntentName } from 'ask-sdk-core';
import {
	DynamoDBClient
} from '@aws-sdk/client-dynamodb';
import {
	DynamoDBDocumentClient,
	PutCommand,
	ScanCommand
} from '@aws-sdk/lib-dynamodb';

const TABLE_EVENTS = process.env.EVENTS_TABLE;
const TABLE_TYPES = process.env.TYPES_TABLE;
const ddb = DynamoDBDocumentClient.from(new DynamoDBClient({}));

/* ───────────────── Launch ─────── */
const LaunchRequestHandler = {
	canHandle: (h) => getRequestType(h.requestEnvelope) === 'LaunchRequest',
	async handle(h) {
		await injectDynamicTypes(h);
		return h.responseBuilder
			.speak('Ready. Say “log seizure”, “log bowel movement”, or “log feeding”.')
			.reprompt('Try “log seizure”')
			.getResponse();
	}
};

/* ───────────────── Intent ─────── */
const LogEventIntentHandler = {
	canHandle: (h) => getRequestType(h.requestEnvelope) === 'IntentRequest'
		&& getIntentName(h.requestEnvelope) === 'LogEventIntent',
	async handle(h) {
		const { eventType, details } = h.requestEnvelope.request.intent.slots;
		const typeMeta = await getTypeMeta(eventType?.value);

		if (!typeMeta) {
			return h.responseBuilder
				.speak(`I don’t recognise ${eventType?.value}.`)
				.getResponse();
		}

		/* Elicit required detail‑slots defined in metadata */
		const missing = Object.entries(typeMeta.detailSchema.slots)
			.find(([slotName]) => !(details && details[slotName]?.value));

		if (missing) {
			const [slotName, spec] = missing;
			return h.responseBuilder
				.addElicitSlotDirective(slotName)
				.speak(spec.prompt)
				.getResponse();
		}

		/* Persist event */
		await ddb.send(new PutCommand({
			TableName: TABLE_EVENTS,
			Item: {
				userId: h.requestEnvelope.context.System.user.userId,
				timestamp: Date.now(),
				eventType: eventType.value,
				details: details
			}
		}));

		return h.responseBuilder
			.speak(`Logged ${eventType.value}.`)
			.getResponse();
	}
};

/* ───────────────── Helpers ─────── */
async function injectDynamicTypes(h) {
	const scan = await ddb.send(new ScanCommand({ TableName: TABLE_TYPES }));
	const values = scan.Items.map(i => ({
		id: i.typeId,
		name: { value: i.name, synonyms: i.synonyms || [] }
	}));

	h.responseBuilder.addDirective({
		type: 'Dialog.UpdateDynamicEntities',
		updateBehavior: 'REPLACE',
		types: [{ name: 'EVENT_TYPE', values }]
	});
}

async function getTypeMeta(name) {
	const scan = await ddb.send(new ScanCommand({
		TableName: TABLE_TYPES,
		FilterExpression: '#n = :n',
		ExpressionAttributeNames: { '#n': 'name' },
		ExpressionAttributeValues: { ':n': name }
	}));
	return scan.Items?.[0];
}

export const handler = Alexa.SkillBuilders.custom()
	.addRequestHandlers(
		LaunchRequestHandler,
		LogEventIntentHandler
	)
	.lambda();

