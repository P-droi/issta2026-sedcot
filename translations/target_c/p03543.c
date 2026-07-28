#include <stdio.h>

int main(int argc, char const* argv[])
{
    int n;
    scanf("%d", &n);
    puts(n % 1000 % 111 == 0 || n / 10 % 111 == 0 ? "Yes" : "No");
    return 0;
}
