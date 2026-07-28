#include <stdio.h>

int main(void) {
	int ch;
	int flag;

	flag = 0;
	while ((ch = getchar()) != '\n')
		flag ^= 1 << ch - 'a';

	puts(flag ? "No" : "Yes");

	return 0;
}
